"""M2-IR-compatible candidate generator with deduplication and pruning tracking."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.linguistics.lexical_store import LexicalStore
from app.linguistics.morphology import analyse_morphological_candidates
from app.linguistics.renderer import render_vocalised_token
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


def _dedupe_key(
    cand: ReadingCandidate, *, canonical_roman: bool = False
) -> tuple[str, str | None, str | None]:
    rom = cand.roman.strip() if cand.roman else None
    deva = cand.devanagari.strip() if cand.devanagari else None
    if canonical_roman:
        rom_k = canonicalize_roman_token(rom).lower() if rom else None
        return ("", deva, rom_k)
    return (cand.phonemic_reading.strip(), deva, rom)


def generate_token_candidates(
    token: SourceToken,
    store: LexicalStore,
    *,
    max_candidates: int = 5,
    allowed_tiers: tuple[str, ...] = ("A", "B"),
    enable_morph: bool = False,
    dedupe_canonical_roman: bool = False,
) -> TokenCandidateSet:
    """Generate provenance-tagged pronunciation candidates for one source token."""
    if token.is_punctuation:
        return TokenCandidateSet(token=token, candidates=[], is_unknown=False)

    if has_explicit_izafat_mark(token.raw_surface):
        token.evidence = [*token.evidence, BoundaryEvidence.EXPLICIT_MARK]

    stored = store.lookup(token.raw_surface, allowed_tiers=allowed_tiers)
    if not stored and enable_morph:
        # Safe lemma-backed morphological fallback (behind feature flag, never overwrites L1/L2).
        morph_hits = analyse_morphological_candidates(token.raw_surface, store)
        m_cands: list[ReadingCandidate] = []
        m_meta: list[dict[str, str | None]] = []
        seen_m: set[tuple[str, str]] = set()
        for idx, mh in enumerate(morph_hits[:max_candidates], start=1):
            stem_readings = store.lookup(mh.stem, allowed_tiers=allowed_tiers)
            if not stem_readings:
                continue
            sr = stem_readings[0]
            rd_s, rr_s = render_vocalised_token(sr.vocalised_urdu)
            base_d = (sr.devanagari or rd_s).strip()
            base_r = canonicalize_roman_token(sr.roman or rr_s).strip()
            if not base_d or not base_r:
                continue
            out_d = base_d + mh.deva_suffix
            out_r = base_r + mh.roman_suffix
            sig = (out_d, out_r.lower())
            if sig in seen_m:
                continue
            seen_m.add(sig)
            try:
                cand = ReadingCandidate(
                    candidate_id=f"{token.token_id}_m{idx}",
                    phonemic_reading=f"{sr.vocalised_urdu}+{mh.suffix}",
                    devanagari=out_d,
                    roman=out_r,
                    source=DecisionSource.RULE,
                    notes=f"morph:{mh.rule_name}|stem={mh.stem}|{sr.level}:{sr.tier}",
                )
            except Exception:  # noqa: BLE001
                continue
            m_cands.append(cand)
            m_meta.append(
                {
                    "level": "MORPH",
                    "tier": sr.tier,
                    "source": f"morph:{mh.rule_name}",
                    "pos": sr.pos,
                    "etymology": sr.etymology,
                    "review_status": "morphology_inferred",
                }
            )
        if m_cands:
            token.candidate_ids = [c.candidate_id for c in m_cands]
            token.evidence = [*token.evidence, BoundaryEvidence.LEXICON]
            token.uncertainty = (
                UncertaintyStatus.CERTAIN if len(m_cands) == 1 else UncertaintyStatus.AMBIGUOUS
            )
            return TokenCandidateSet(
                token=token,
                candidates=m_cands,
                candidate_meta=m_meta,
                pruned_count=max(0, len(morph_hits) - max_candidates),
                is_unknown=False,
            )

    if not stored:
        token.uncertainty = UncertaintyStatus.UNRESOLVED
        return TokenCandidateSet(token=token, candidates=[], is_unknown=True)

    deduped: list[ReadingCandidate] = []
    deduped_meta: list[dict[str, str | None]] = []
    seen_idx: dict[tuple[str, str | None, str | None], int] = {}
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
        key = _dedupe_key(cand, canonical_roman=dedupe_canonical_roman)
        if key in seen_idx:
            # Preserve merged provenance when deduplicating equivalent candidates.
            prev_i = seen_idx[key]
            prev = deduped[prev_i]
            deduped[prev_i] = prev.model_copy(
                update={"notes": f"{prev.notes};merged={r.level}:{r.tier}"}
            )
            continue
        seen_idx[key] = len(deduped)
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
