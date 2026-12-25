"""File-backed cache and strict INR budget ledger for controlled M4 live experiments.

All cache files and logs live under gitignored `local_cache/m4_experiments/`.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class BudgetExceededError(RuntimeError):
    """Raised before dispatching a call that would exceed the configured INR ceiling."""


class ExperimentCacheAndLedger:
    """Deterministic JSON response cache paired with an append-only JSONL cost ledger."""

    def __init__(self, cache_dir: Path, *, max_budget_inr: float = 10.0) -> None:
        self.cache_dir = cache_dir
        self.responses_dir = cache_dir / "responses"
        self.ledger_path = cache_dir / "ledger.jsonl"
        self.max_budget_inr = max_budget_inr
        self.responses_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def make_key(payload: dict[str, Any]) -> str:
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(self, key: str) -> dict[str, Any] | None:
        path = self.responses_dir / f"{key}.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def put(self, key: str, data: dict[str, Any]) -> None:
        path = self.responses_dir / f"{key}.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def spent_inr(self) -> float:
        if not self.ledger_path.exists():
            return 0.0
        total = 0.0
        for line in self.ledger_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            entry = json.loads(line)
            total += float(entry.get("estimated_cost_inr") or 0.0)
        return round(total, 8)

    def check_preflight(self, estimated_next_cost_inr: float) -> None:
        projected = self.spent_inr() + estimated_next_cost_inr
        if projected > self.max_budget_inr:
            raise BudgetExceededError(
                f"Preflight blocked: spent ₹{self.spent_inr():.6f} + "
                f"est ₹{estimated_next_cost_inr:.6f} exceeds ceiling ₹{self.max_budget_inr:.2f}."
            )

    def record_call(
        self,
        *,
        experiment_id: str,
        method: str,
        model_id: str,
        input_tokens: int,
        output_tokens: int,
        reasoning_tokens: int,
        estimated_cost_inr: float,
        latency_ms: float,
        status: str,
        cached: bool,
    ) -> None:
        entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            "experiment_id": experiment_id,
            "method": method,
            "model_id": model_id,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "reasoning_tokens": reasoning_tokens,
            "estimated_cost_inr": round(estimated_cost_inr, 8),
            "latency_ms": round(latency_ms, 2),
            "status": status,
            "cached": cached,
        }
        with self.ledger_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
