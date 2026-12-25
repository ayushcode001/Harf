"""Offline unit tests for Harf's source-aligned IR schema (M2).

Uses small author-created synthetic examples only. Never copies private
reference verses into Git. An optional aggregate check for the local private
reference pack is skipped cleanly in CI when the directory is absent.
"""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.schemas.ir import (
    BoundaryEvidence,
    BoundaryLink,
    BoundaryType,
    CodePointSpan,
    DecisionSource,
    MisraIR,
    PhonemicFeatures,
    ReadingCandidate,
    ReviewStatus,
    SherIR,
    SourceToken,
    UncertaintyStatus,
)

PRIVATE_REF_DIR = Path(__file__).resolve().parents[2] / "data" / "private" / "Harf_Reference"


def _tok(
    raw_text: str,
    surface: str,
    token_id: str,
    line_id: str = "L1",
    *,
    start_from: int = 0,
    lookup_key: str | None = None,
    candidate_ids: list[str] | None = None,
    selected_candidate_id: str | None = None,
    is_punctuation: bool = False,
    is_written_conjunction: bool = False,
    evidence: list[BoundaryEvidence] | None = None,
    uncertainty: UncertaintyStatus = UncertaintyStatus.CERTAIN,
    review_status: ReviewStatus = ReviewStatus.UNREVIEWED,
    alternatives: list[str] | None = None,
) -> SourceToken:
    start = raw_text.index(surface, start_from)
    end = start + len(surface)
    return SourceToken(
        token_id=token_id,
        line_id=line_id,
        span=CodePointSpan(start=start, end=end),
        raw_surface=surface,
        lookup_key=lookup_key if lookup_key is not None else surface,
        is_punctuation=is_punctuation,
        is_written_conjunction=is_written_conjunction,
        candidate_ids=candidate_ids or [],
        selected_candidate_id=selected_candidate_id,
        alternatives=alternatives or [],
        evidence=evidence or [],
        uncertainty=uncertainty,
        review_status=review_status,
    )


def test_invalid_source_spans_rejected() -> None:
    with pytest.raises(ValidationError):
        CodePointSpan(start=3, end=3)
    with pytest.raises(ValidationError):
        CodePointSpan(start=5, end=2)
    with pytest.raises(ValidationError):
        CodePointSpan(start=-1, end=2)

    with pytest.raises(ValidationError, match="exceeds raw_text length"):
        MisraIR(
            line_id="L1",
            raw_text="دل",
            tokens=[
                SourceToken(
                    token_id="t1",
                    line_id="L1",
                    span=CodePointSpan(start=0, end=5),
                    raw_surface="دل",
                    lookup_key="دل",
                )
            ],
        )

    with pytest.raises(ValidationError, match="surface mismatch"):
        MisraIR(
            line_id="L1",
            raw_text="دل جان",
            tokens=[
                SourceToken(
                    token_id="t1",
                    line_id="L1",
                    span=CodePointSpan(start=0, end=2),
                    raw_surface="جا",
                    lookup_key="جا",
                )
            ],
        )


def test_missing_candidate_id_rejected() -> None:
    raw = "دل"
    with pytest.raises(ValidationError, match="unknown candidate_id"):
        MisraIR(
            line_id="L1",
            raw_text=raw,
            tokens=[_tok(raw, "دل", "t1", candidate_ids=["c_missing"])],
        )

    with pytest.raises(ValidationError, match="not listed in candidate_ids"):
        MisraIR(
            line_id="L1",
            raw_text=raw,
            candidates=[ReadingCandidate(candidate_id="c1", phonemic_reading="dil", roman="dil")],
            tokens=[_tok(raw, "دل", "t1", candidate_ids=[], selected_candidate_id="c1")],
        )


def test_target_script_validation_rejects_perso_arabic_leakage() -> None:
    with pytest.raises(ValidationError, match="Devanagari"):
        ReadingCandidate(candidate_id="c1", phonemic_reading="lab", devanagari="لب")

    with pytest.raises(ValidationError, match="Roman"):
        ReadingCandidate(candidate_id="c2", phonemic_reading="lab", roman="lab لب")


def test_marked_and_inferred_izafat_in_same_chain() -> None:
    # Synthetic author-created phrase with explicit U+0650 kasra + inferred second link.
    raw = "نورِ چشم دل"
    t1 = _tok(raw, "نورِ", "t1", lookup_key="نور", evidence=[BoundaryEvidence.EXPLICIT_MARK])
    t2 = _tok(raw, "چشم", "t2", evidence=[BoundaryEvidence.LEXICON])
    t3 = _tok(raw, "دل", "t3")

    misra = MisraIR(
        line_id="L1",
        raw_text=raw,
        tokens=[t1, t2, t3],
        boundaries=[
            BoundaryLink(
                boundary_id="b1",
                line_id="L1",
                from_token_id="t1",
                to_token_id="t2",
                boundary_type=BoundaryType.IZAFAT,
                evidence=[BoundaryEvidence.EXPLICIT_MARK],
                decision_source=DecisionSource.EXPLICIT_MARK,
                uncertainty=UncertaintyStatus.CERTAIN,
            ),
            BoundaryLink(
                boundary_id="b2",
                line_id="L1",
                from_token_id="t2",
                to_token_id="t3",
                boundary_type=BoundaryType.IZAFAT,
                evidence=[BoundaryEvidence.CONTEXT_MODEL],
                decision_source=DecisionSource.SARVAM_105B,
                uncertainty=UncertaintyStatus.AMBIGUOUS,
            ),
        ],
    )
    assert misra.boundaries[0].evidence == [BoundaryEvidence.EXPLICIT_MARK]
    assert misra.boundaries[1].evidence == [BoundaryEvidence.CONTEXT_MODEL]


def test_compound_space_and_written_conjunction_preservation() -> None:
    # Synthetic phrase combining COMPOUND, ATF (with traceable written و), and SPACE.
    raw = "شب و روز خوش،"
    t1 = _tok(raw, "شب", "t1")
    t_waw = _tok(raw, "و", "t2", is_written_conjunction=True)
    t3 = _tok(raw, "روز", "t3")
    t4 = _tok(raw, "خوش", "t4")
    t_punct = _tok(raw, "،", "t5", is_punctuation=True)

    misra = MisraIR(
        line_id="L1",
        raw_text=raw,
        tokens=[t1, t_waw, t3, t4, t_punct],
        boundaries=[
            BoundaryLink(
                boundary_id="b_atf",
                line_id="L1",
                from_token_id="t1",
                to_token_id="t3",
                boundary_type=BoundaryType.ATF,
                connector_token_id="t2",
                evidence=[BoundaryEvidence.EXPLICIT_MARK, BoundaryEvidence.RULE],
            ),
            BoundaryLink(
                boundary_id="b_space",
                line_id="L1",
                from_token_id="t3",
                to_token_id="t4",
                boundary_type=BoundaryType.SPACE,
                evidence=[BoundaryEvidence.RULE],
            ),
        ],
    )
    assert misra.boundaries[0].connector_token_id == "t2"
    assert raw[t_waw.span.start : t_waw.span.end] == "و"
    assert misra.tokens[-1].is_punctuation is True

    # Compound example without inserted Izāfat vowel
    raw_cmp = "دل شاد"
    cmp_misra = MisraIR(
        line_id="L2",
        raw_text=raw_cmp,
        tokens=[_tok(raw_cmp, "دل", "c1", "L2"), _tok(raw_cmp, "شاد", "c2", "L2")],
        boundaries=[
            BoundaryLink(
                boundary_id="bc1",
                line_id="L2",
                from_token_id="c1",
                to_token_id="c2",
                boundary_type=BoundaryType.COMPOUND,
                evidence=[BoundaryEvidence.LEXICON],
            )
        ],
    )
    assert cmp_misra.boundaries[0].boundary_type == BoundaryType.COMPOUND


def test_cross_line_boundary_rejected_and_sher_roundtrips() -> None:
    l1 = MisraIR(line_id="L1", raw_text="شب", tokens=[_tok("شب", "شب", "t1", "L1")])
    l2 = MisraIR(line_id="L2", raw_text="روز", tokens=[_tok("روز", "روز", "t2", "L2")])

    sher = SherIR(sher_id="S_SYN_1", raw_text="شب\nروز", lines=[l1, l2], verified_bahr=None)
    assert sher.reconstruct_raw_text() == "شب\nروز"

    with pytest.raises(ValidationError, match="cross-line"):
        MisraIR(
            line_id="L1",
            raw_text="شب",
            tokens=[_tok("شب", "شب", "t1", "L1")],
            boundaries=[
                BoundaryLink(
                    boundary_id="b_bad",
                    line_id="L1",
                    from_token_id="t1",
                    to_token_id="t2",
                    boundary_type=BoundaryType.IZAFAT,
                )
            ],
        )


def test_uncertain_word_nasalisation_combining_marks_and_unicode_equivalence() -> None:
    # Includes Noon Ghunna (ں), tashdid (ّ), combining hamza above (ۂ), and NFC lookup.
    raw = "مُحبّت جذبۂ خوں"
    t1 = _tok(
        raw,
        "مُحبّت",
        "t1",
        lookup_key=unicodedata.normalize("NFC", "محبت"),
        candidate_ids=["c_moh"],
        selected_candidate_id="c_moh",
        alternatives=["muhabbat"],
        uncertainty=UncertaintyStatus.AMBIGUOUS,
        review_status=ReviewStatus.PENDING_HUMAN_REVIEW,
    )
    t2 = _tok(raw, "جذبۂ", "t2", lookup_key="جذبہ")
    t3 = _tok(raw, "خوں", "t3", lookup_key="خوں")

    cand = ReadingCandidate(
        candidate_id="c_moh",
        phonemic_reading="mohabbat",
        devanagari="मोहब्बत",
        roman="mohabbat",
        features=PhonemicFeatures(
            short_vowels=["o", "a", "a"],
            gemination=True,
            syllable_weights=["=", "-", "-"],
        ),
        source=DecisionSource.LEXICON,
    )
    misra = MisraIR(line_id="L1", raw_text=raw, tokens=[t1, t2, t3], candidates=[cand])
    assert "\u0651" in misra.tokens[0].raw_surface
    assert "\u06c2" in misra.tokens[1].raw_surface
    assert "\u06ba" in misra.tokens[2].raw_surface
    assert misra.tokens[0].lookup_key == "محبت"
    assert misra.tokens[0].uncertainty == UncertaintyStatus.AMBIGUOUS
    assert misra.tokens[0].review_status == ReviewStatus.PENDING_HUMAN_REVIEW


def test_code_point_span_contract_with_non_bmp_prefix() -> None:
    # Non-BMP char takes 1 Python code point but 2 UTF-16 code units in JS.
    raw = "📖 دل"
    tok = _tok(raw, "دل", "t1")
    assert (tok.span.start, tok.span.end) == (2, 4)
    assert raw[tok.span.start : tok.span.end] == "دل"


@pytest.mark.skipif(
    not (PRIVATE_REF_DIR / "lines.jsonl").exists(),
    reason="Private local reference pack absent (expected in clean CI).",
)
def test_private_reference_pack_aggregates_only() -> None:
    lines = [
        json.loads(line)
        for line in (PRIVATE_REF_DIR / "lines.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(lines) == 114
    assert len({row["id"] for row in lines}) == 114
    assert len(list(PRIVATE_REF_DIR.glob("scan_*.png"))) == 4
