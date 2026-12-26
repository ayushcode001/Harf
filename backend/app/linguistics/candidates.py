"""M2-IR-compatible candidate generator with deduplication and pruning tracking."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.linguistics.lexical_store import LexicalStore
from app.linguistics.roman_normalizer import canonicalize_roman_token
from app.linguistics.unicode_utils import has_explicit_izafat_mark
from app.schemas.ir import (
    BoundaryEvidence,
    DecisionSource,
    ReadingCandidate,
    SourceToken,
    UncertaintyStatus,
)


@dataclass
class TokenCandidateSet:
    """Candidates produced for a single source token."""

    token: SourceToken
    candidates: list[ReadingCandidate] = field(default_factory=list)
    candidate_meta: list[dict[str, str | None]] = field(default_factory=list)
    pruned_count: int = 0
    is_unknown: bool = False


def _dedupe_key(cand: ReadingCandidate) -> tuple[str, str | None, str | None]:
    return (
        cand.phonemic_reading.strip(),
        cand.devanagari.strip() if cand.devanagari else None,
        cand.roman.strip() if cand.roman else None,
    )


def generate_token_candidates(
    token: SourceToken,
    store: LexicalStore,
    *,
    max_candidates: int = 5,
    allowed_tiers: tuple[str, ...] = ("A", "B"),
) -> TokenCandidateSet:
    """Generate provenance-tagged pronunciation candidates for one source token."""
    if token.is_punctuation:
        return TokenCandidateSet(token=token, candidates=[], is_unknown=False)

    if has_explicit_izafat_mark(token.raw_surface):
        token.evidence = [*token.evidence, BoundaryEvidence.EXPLICIT_MARK]

    stored = store.lookup(token.raw_surface, allowed_tiers=allowed_tiers)
    if not stored:
        token.uncertainty = UncertaintyStatus.UNRESOLVED
        return TokenCandidateSet(token=token, candidates=[], is_unknown=True)

    deduped: list[ReadingCandidate] = []
    deduped_meta: list[dict[str, str | None]] = []
    seen: set[tuple[str, str | None, str | None]] = set()
    for idx, r in enumerate(stored, start=1):
        # Skip candidates that accidentally contain Perso-Arabic in target fields
        try:
            canon_roman = canonicalize_roman_token(r.roman, source=r.level) if r.roman else None
            cand = ReadingCandidate(
                candidate_id=f"{token.token_id}_c{idx}",
                phonemic_reading=r.vocalised_urdu,
                devanagari=r.devanagari,
                roman=canon_roman,
                source=DecisionSource.LEXICON,
                notes=(
                    f"{r.level}:{r.tier}:{r.source}"
                    + (f"|{r.gloss_hint}" if r.gloss_hint else "")
                    + (f"|raw_roman={r.roman}" if r.roman and canon_roman != r.roman else "")
                ),
            )
        except Exception:  # noqa: BLE001
            continue
        key = _dedupe_key(cand)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(cand)
        deduped_meta.append(
            {
                "level": r.level,
                "tier": r.tier,
                "source": r.source,
                "pos": r.pos,
                "etymology": r.etymology,
                "review_status": r.review_status,
            }
        )

    if not deduped:
        token.uncertainty = UncertaintyStatus.UNRESOLVED
        return TokenCandidateSet(token=token, candidates=[], is_unknown=True)

    pruned = max(0, len(deduped) - max_candidates)
    kept = deduped[:max_candidates]
    kept_meta = deduped_meta[:max_candidates]
    token.candidate_ids = [c.candidate_id for c in kept]
    if len(kept) == 1:
        token.evidence = [*token.evidence, BoundaryEvidence.LEXICON]
        token.uncertainty = UncertaintyStatus.CERTAIN
    else:
        token.evidence = [*token.evidence, BoundaryEvidence.LEXICON]
        token.uncertainty = UncertaintyStatus.AMBIGUOUS

    return TokenCandidateSet(
        token=token,
        candidates=kept,
        candidate_meta=kept_meta,
        pruned_count=pruned,
        is_unknown=False,
    )
