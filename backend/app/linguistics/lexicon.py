"""Lexicon interface preserving homograph alternatives and source provenance."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from pydantic import BaseModel, Field

from app.linguistics.unicode_utils import normalise_lookup_key, tokenise_misra


class LexiconReading(BaseModel):
    """One pronunciation reading for an Urdu lexical item."""

    reading_id: str
    vocalised_urdu: str
    devanagari: str
    roman: str
    pos: str | None = None
    etymology: str | None = None
    gloss_hint: str | None = None
    source: str
    verification_status: str = "development_seed"


class LexiconEntry(BaseModel):
    """One surface word holding one or more pronunciation candidates (never collapsed)."""

    urdu: str
    lookup_key: str
    readings: list[LexiconReading] = Field(min_length=1)

    @property
    def is_ambiguous(self) -> bool:
        return len(self.readings) > 1


class LexiconCoverageReport(BaseModel):
    """Aggregate-only coverage stats (safe for private datasets — no words exposed)."""

    total_tokens: int
    unique_tokens: int
    covered_tokens: int
    covered_unique: int
    ambiguous_tokens: int
    ambiguous_unique: int
    unknown_tokens: int
    unknown_unique: int
    entries_with_pronunciation: int
    token_coverage_rate: float
    unique_coverage_rate: float


class UrduLexicon:
    """In-memory lexicon supporting exact and normalised lookup + compound hints."""

    def __init__(
        self,
        entries: list[LexiconEntry],
        *,
        compounds: list[tuple[str, str]] | None = None,
    ) -> None:
        self._exact: dict[str, LexiconEntry] = {}
        self._normalised: dict[str, list[LexiconEntry]] = {}
        for entry in entries:
            self._exact[entry.urdu] = entry
            self._normalised.setdefault(entry.lookup_key, []).append(entry)
        self._compounds: set[tuple[str, str]] = {
            (normalise_lookup_key(a), normalise_lookup_key(b)) for a, b in (compounds or [])
        }
        self._entry_count = len(entries)

    @classmethod
    def from_json(cls, path: Path) -> UrduLexicon:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = [LexiconEntry.model_validate(item) for item in data.get("entries", [])]
        compounds = [(pair[0], pair[1]) for pair in data.get("compounds", [])]
        return cls(entries, compounds=compounds)

    def __len__(self) -> int:
        return self._entry_count

    def lookup(self, surface: str) -> list[LexiconReading]:
        """Return all matching readings for `surface` (never collapses homographs)."""
        if surface in self._exact:
            return list(self._exact[surface].readings)
        key = normalise_lookup_key(surface)
        matches = self._normalised.get(key, [])
        readings: list[LexiconReading] = []
        seen_ids: set[str] = set()
        for entry in matches:
            for r in entry.readings:
                if r.reading_id not in seen_ids:
                    readings.append(r)
                    seen_ids.add(r.reading_id)
        return readings

    def is_known_compound(self, left_surface: str, right_surface: str) -> bool:
        return (
            normalise_lookup_key(left_surface),
            normalise_lookup_key(right_surface),
        ) in self._compounds

    def measure_coverage(self, lines: list[str]) -> LexiconCoverageReport:
        """Compute aggregate token & unique vocabulary coverage without leaking text."""
        counts: Counter[str] = Counter()
        for idx, line in enumerate(lines, start=1):
            for tok in tokenise_misra(line, f"c{idx}"):
                if tok.is_punctuation:
                    continue
                counts[tok.lookup_key] += 1

        total_tok = sum(counts.values())
        uniq_tok = len(counts)
        cov_tok = cov_uniq = amb_tok = amb_uniq = unk_tok = unk_uniq = 0
        for key, freq in counts.items():
            readings = self.lookup(key)
            if not readings:
                unk_tok += freq
                unk_uniq += 1
            else:
                cov_tok += freq
                cov_uniq += 1
                if len(readings) > 1:
                    amb_tok += freq
                    amb_uniq += 1

        return LexiconCoverageReport(
            total_tokens=total_tok,
            unique_tokens=uniq_tok,
            covered_tokens=cov_tok,
            covered_unique=cov_uniq,
            ambiguous_tokens=amb_tok,
            ambiguous_unique=amb_uniq,
            unknown_tokens=unk_tok,
            unknown_unique=unk_uniq,
            entries_with_pronunciation=self._entry_count,
            token_coverage_rate=round(cov_tok / total_tok, 4) if total_tok else 0.0,
            unique_coverage_rate=round(cov_uniq / uniq_tok, 4) if uniq_tok else 0.0,
        )
