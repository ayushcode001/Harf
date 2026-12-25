"""M6.5 — Bounded n-gram multiword expression (MWE) boundary evidence matcher.

Provides supporting evidence only — never overrides explicit source diacritics.
Handles overlapping phrases transparently by returning all matched spans.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.linguistics.lexical_store import LexicalStore, MwePhraseRecord
from app.schemas.ir import SourceToken


@dataclass(frozen=True)
class MweMatch:
    """One matched phrase spanning tokens `[start_idx, end_idx)` (content tokens)."""

    start_idx: int
    end_idx: int
    record: MwePhraseRecord


def find_mwe_matches(
    content_tokens: list[SourceToken],
    store: LexicalStore,
    *,
    max_ngram: int = 4,
) -> list[MweMatch]:
    """Return all matching MWE phrase records (longest first on overlap)."""
    matches: list[MweMatch] = []
    n = len(content_tokens)
    for size in range(min(max_ngram, n), 1, -1):
        for start in range(0, n - size + 1):
            phrase = " ".join(t.lookup_key for t in content_tokens[start : start + size])
            for rec in store.lookup_mwe(phrase):
                matches.append(MweMatch(start_idx=start, end_idx=start + size, record=rec))
    return matches
