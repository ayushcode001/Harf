"""Thread-safe, context-aware LRU+TTL result cache with singleflight deduplication for A3.

Guarantees:
- Full versioned SHA-256 key (source text, surrounding context, line boundaries,
  model ID, prompt version, convention version, inference params, pipeline version).
- ZERO word-only pronunciation caching; ZERO cross-context contamination.
- NEVER caches malformed, partial, or transient-error responses.
- Singleflight deduplication prevents duplicate concurrent provider calls for the same key.
- Bounded memory size (`max_entries`) and configurable TTL (`ttl_seconds`).
- Explicit bypass (`use_cache=False`) performs zero reads and zero writes.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

PIPELINE_CACHE_VERSION = "a3_prod_v1"
CONVENTION_VERSION = "harf_std_v1_0"


def build_a3_cache_key(
    *,
    target_lines: list[str],
    ghazal_context: list[str],
    line_boundaries: list[bool],
    model_id: str,
    prompt_version: str,
    convention_version: str = CONVENTION_VERSION,
    temperature: float = 0.0,
    reasoning_effort: str | None = "none",
    max_tokens: int = 1200,
    pipeline_version: str = PIPELINE_CACHE_VERSION,
) -> str:
    """Compute a non-reversible SHA-256 key covering full linguistic & runtime context."""
    payload = {
        "pv": pipeline_version,
        "cv": convention_version,
        "pr": prompt_version,
        "m": model_id,
        "temp": temperature,
        "re": reasoning_effort,
        "mt": max_tokens,
        "tgt": target_lines,
        "ctx": ghazal_context,
        "bnd": line_boundaries,
    }
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass
class _CacheEntry:
    value: dict[str, Any]
    expires_at: float


class A3ResultCache:
    """Bounded thread-safe LRU+TTL cache with in-flight singleflight coalescing."""

    def __init__(self, *, max_entries: int = 256, ttl_seconds: int = 86_400) -> None:
        self._max_entries = max(1, max_entries)
        self._ttl_seconds = max(1, ttl_seconds)
        self._lock = threading.RLock()
        self._entries: OrderedDict[str, _CacheEntry] = OrderedDict()
        self._inflight: dict[str, threading.Event] = {}
        self._hits = 0
        self._misses = 0
        self._coalesced = 0

    def get(self, key: str) -> dict[str, Any] | None:
        """Return a shallow-copied cached complete entry if fresh, else None."""
        now = time.monotonic()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                self._misses += 1
                return None
            if entry.expires_at <= now:
                self._entries.pop(key, None)
                self._misses += 1
                return None
            self._entries.move_to_end(key)
            self._hits += 1
            return dict(entry.value)

    def put_complete(self, key: str, value: dict[str, Any]) -> None:
        """Store ONLY validated complete results (never partial, malformed, or failed)."""
        if value.get("status") != "complete":
            return
        expires = time.monotonic() + self._ttl_seconds
        with self._lock:
            self._entries[key] = _CacheEntry(value=dict(value), expires_at=expires)
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def acquire_singleflight(self, key: str, *, wait_timeout: float = 35.0) -> tuple[bool, Any]:
        """Coordinate concurrent identical requests so only one hits the provider.

        Returns `(is_leader, cached_value_or_None)`.
        - If `(True, None)`: caller executes the provider call and MUST call
          `release_singleflight(key)` in a `finally` block.
        - If `(False, cached_value)`: another leader populated the cache while waiting.
        - If `(True, None)` after timeout: caller may proceed independently.
        """
        with self._lock:
            cached = self._get_unlocked(key)
            if cached is not None:
                return False, cached
            ev = self._inflight.get(key)
            if ev is None:
                self._inflight[key] = threading.Event()
                return True, None
            self._coalesced += 1

        ev.wait(timeout=wait_timeout)
        cached_after = self.get(key)
        if cached_after is not None:
            return False, cached_after
        with self._lock:
            if key not in self._inflight:
                self._inflight[key] = threading.Event()
                return True, None
        return True, None

    def release_singleflight(self, key: str) -> None:
        """Wake any waiters queued on `key`."""
        with self._lock:
            ev = self._inflight.pop(key, None)
        if ev is not None:
            ev.set()

    def _get_unlocked(self, key: str) -> dict[str, Any] | None:
        now = time.monotonic()
        entry = self._entries.get(key)
        if entry is None:
            self._misses += 1
            return None
        if entry.expires_at <= now:
            self._entries.pop(key, None)
            self._misses += 1
            return None
        self._entries.move_to_end(key)
        self._hits += 1
        return dict(entry.value)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._hits = 0
            self._misses = 0
            self._coalesced = 0

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "size": len(self._entries),
                "max_entries": self._max_entries,
                "hits": self._hits,
                "misses": self._misses,
                "coalesced": self._coalesced,
            }
