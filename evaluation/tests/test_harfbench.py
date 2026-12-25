"""Comprehensive offline tests for HarfBench M3 infrastructure.

Uses strictly author-created synthetic examples (never copies private verses).
Optional private-pack test skips cleanly in CI when private data is absent.
"""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

import pytest
from evaluation.adapters.private_reference import load_private_reference_dataset
from evaluation.adapters.review_workflow import (
    export_review_tsv,
    import_review_tsv,
    neutralise_spreadsheet_cell,
)
from evaluation.adapters.splits import assign_group_splits, audit_dataset_splits
from evaluation.cli import main as cli_main
from evaluation.metrics.core import edit_distance_counts, evaluate_predictions, split_graphemes
from evaluation.reporting.report import render_report_json
from evaluation.schemas.dataset import (
    HarfBenchDataset,
    HarfBenchReviewStatus,
    HarfBenchSample,
    HarfBenchSplit,
    MisraAnnotation,
)
from evaluation.schemas.evaluation import (
    ErrorCategory,
    EvaluationConfig,
    PredictionItem,
    PredictionSet,
    PredictionStatus,
)
from pydantic import ValidationError

from app.schemas.ir import (
    BoundaryEvidence,
    BoundaryLink,
    BoundaryType,
    CodePointSpan,
    MisraIR,
    ReadingCandidate,
    SherIR,
    SourceToken,
)

PRIVATE_LINES = (
    Path(__file__).resolve().parents[2] / "data" / "private" / "Harf_Reference" / "lines.jsonl"
)
SYN_DATASET = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic_dataset.json"
SYN_PREDS = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic_predictions.json"


def _make_sample(
    sample_id: str,
    poem_group_id: str,
    raw_urdu: str,
    deva: str | None,
    roman: str | None,
    *,
    split: HarfBenchSplit = HarfBenchSplit.DEVELOPMENT,
    status: HarfBenchReviewStatus = HarfBenchReviewStatus.ACCEPTED,
    accepted_roman_variants: list[str] | None = None,
    boundaries: list[BoundaryLink] | None = None,
) -> HarfBenchSample:
    ur_lines = raw_urdu.split("\n")
    dv_lines = deva.split("\n") if deva is not None else [None] * len(ur_lines)
    rm_lines = roman.split("\n") if roman is not None else [None] * len(ur_lines)
    misras = []
    for idx, (ul, dl, rl) in enumerate(zip(ur_lines, dv_lines, rm_lines, strict=True), start=1):
        lid = f"{sample_id}-L{idx}"
        m_bounds = [b for b in (boundaries or []) if b.line_id == lid]
        misras.append(
            MisraAnnotation(
                line_id=lid,
                order=idx,
                raw_urdu=ul,
                supplied_devanagari=dl,
                supplied_roman=rl,
                canonical_devanagari=dl,
                canonical_roman=rl,
                accepted_roman_variants=accepted_roman_variants or [],
                boundaries=m_bounds,
            )
        )
    return HarfBenchSample(
        sample_id=sample_id,
        poem_group_id=poem_group_id,
        source_id="synthetic",
        split=split,
        sher_id=sample_id,
        misra_ids=[m.line_id for m in misras],
        raw_urdu=raw_urdu,
        misras=misras,
        supplied_devanagari=deva,
        supplied_roman=roman,
        canonical_devanagari=deva,
        canonical_roman=roman,
        accepted_roman_variants=accepted_roman_variants or [],
        annotation_status=status,
    )


def _ds(samples: list[HarfBenchSample], dataset_id: str = "t") -> HarfBenchDataset:
    return HarfBenchDataset(dataset_id=dataset_id, is_synthetic=True, samples=samples)


def test_hand_calculated_edit_distance_cer_wer_uncapped() -> None:
    # ref="ab", hyp="abcd" -> 0 sub, 0 del, 2 ins, N=2 -> rate = 2/2 = 1.0
    assert edit_distance_counts(list("ab"), list("abcd")) == (0, 0, 2, 2)
    # ref="a", hyp="wxyz" -> 1 sub, 0 del, 3 ins, N=1 -> rate = 4/1 = 4.0 (uncapped!)
    s, d, i, n = edit_distance_counts(list("a"), list("wxyz"))
    assert (s + d + i) / n == pytest.approx(4.0)
    # empty reference handled explicitly
    assert edit_distance_counts([], list("abc")) == (0, 0, 3, 0)
    # grapheme clusters keep base+matra together in Devanagari
    assert len(split_graphemes("दिल")) == 2  # दि + ल
    assert len(list("दिल")) == 3  # द + ि + ल


def test_1_perfect_exact_match_and_28_determinism() -> None:
    sample = _make_sample("S1", "P1", "دل\nجان", "दिल\nजान", "dil\njān")
    ds = _ds([sample])
    preds = PredictionSet(
        baseline_id="perfect",
        predictions=[
            PredictionItem(
                sample_id="S1", predicted_devanagari="दिल\nजान", predicted_roman="dil\njān"
            )
        ],
    )
    r1 = evaluate_predictions(ds, preds)
    r2 = evaluate_predictions(ds, preds)
    assert r1.orthographic.exact_sher_match_devanagari.value == 1.0
    assert r1.orthographic.exact_sher_match_roman.value == 1.0
    assert r1.orthographic.cer_codepoint_roman.value == 0.0
    assert r1.orthographic.wer_roman.value == 0.0
    assert render_report_json(r1) == render_report_json(r2)


def test_2_unicode_nfc_equivalence_vs_exact_match() -> None:
    nfc = unicodedata.normalize("NFC", "j\u0101n")
    nfd = unicodedata.normalize("NFD", "j\u0101n")
    assert nfc != nfd  # visually identical, different code points
    ds = _ds([_make_sample("S1", "P1", "جان", "जान", nfc)])
    preds = PredictionSet(
        baseline_id="nfd",
        predictions=[
            PredictionItem(sample_id="S1", predicted_devanagari="जान", predicted_roman=nfd)
        ],
    )
    r = evaluate_predictions(ds, preds)
    assert r.orthographic.exact_sher_match_roman.value == 0.0
    assert r.orthographic.nfc_match_roman.value == 1.0


def test_3_4_5_izafat_missing_false_and_wrong_position_precision_recall_f1() -> None:
    # Gold: b1=IZAFAT(explicit), b2=SPACE, b3=IZAFAT(implicit)
    # Pred: b1=SPACE (FN), b2=IZAFAT (FP!), b3=IZAFAT (TP) -> right count (2 vs 2) WRONG positions!
    gold_b = [
        BoundaryLink(
            boundary_id="b1",
            line_id="S1-L1",
            from_token_id="t1",
            to_token_id="t2",
            boundary_type=BoundaryType.IZAFAT,
            evidence=[BoundaryEvidence.EXPLICIT_MARK],
        ),
        BoundaryLink(
            boundary_id="b2",
            line_id="S1-L1",
            from_token_id="t2",
            to_token_id="t3",
            boundary_type=BoundaryType.SPACE,
        ),
        BoundaryLink(
            boundary_id="b3",
            line_id="S1-L1",
            from_token_id="t3",
            to_token_id="t4",
            boundary_type=BoundaryType.IZAFAT,
            evidence=[BoundaryEvidence.LEXICON],
        ),
    ]
    pred_b = [
        BoundaryLink(
            boundary_id="b1",
            line_id="S1-L1",
            from_token_id="t1",
            to_token_id="t2",
            boundary_type=BoundaryType.SPACE,
        ),
        BoundaryLink(
            boundary_id="b2",
            line_id="S1-L1",
            from_token_id="t2",
            to_token_id="t3",
            boundary_type=BoundaryType.IZAFAT,
        ),
        BoundaryLink(
            boundary_id="b3",
            line_id="S1-L1",
            from_token_id="t3",
            to_token_id="t4",
            boundary_type=BoundaryType.IZAFAT,
        ),
    ]
    ds = _ds([_make_sample("S1", "P1", "ا ب ج د", "अ ब ज द", "a b j d", boundaries=gold_b)])
    preds = PredictionSet(
        baseline_id="pos_err",
        predictions=[
            PredictionItem(
                sample_id="S1",
                predicted_devanagari="अ ब ज द",
                predicted_roman="a b j d",
                predicted_boundaries=pred_b,
            )
        ],
    )
    r = evaluate_predictions(ds, preds)
    # TP=1, FP=1, FN=1 -> P=0.5, R=0.5, F1=0.5 (NOT 1.0 even though counts both equal 2!)
    assert r.grammatical.izafat_precision.value == pytest.approx(0.5)
    assert r.grammatical.izafat_recall.value == pytest.approx(0.5)
    assert r.grammatical.izafat_f1.value == pytest.approx(0.5)
    assert r.grammatical.explicit_izafat_preservation.value == pytest.approx(0.0)
    assert r.grammatical.implicit_izafat_recovery.value == pytest.approx(1.0)
    assert r.grammatical.false_izafat_insertion_rate.value == pytest.approx(1.0)
    assert r.error_counts[ErrorCategory.E05_MISSING_IZAFAT.value] == 1
    assert r.error_counts[ErrorCategory.E06_FALSE_IZAFAT_INSERTION.value] == 1


def test_6_compound_mistaken_for_izafat_and_7_written_atf_preservation() -> None:
    gold_b = [
        BoundaryLink(
            boundary_id="b1",
            line_id="S1-L1",
            from_token_id="t1",
            to_token_id="t2",
            boundary_type=BoundaryType.COMPOUND,
        ),
        BoundaryLink(
            boundary_id="b2",
            line_id="S1-L1",
            from_token_id="t2",
            to_token_id="t4",
            boundary_type=BoundaryType.ATF,
            connector_token_id="t3",
        ),
    ]
    pred_b = [
        BoundaryLink(
            boundary_id="b1",
            line_id="S1-L1",
            from_token_id="t1",
            to_token_id="t2",
            boundary_type=BoundaryType.IZAFAT,
        ),
        BoundaryLink(
            boundary_id="b2",
            line_id="S1-L1",
            from_token_id="t2",
            to_token_id="t4",
            boundary_type=BoundaryType.ATF,
            connector_token_id="t3",
        ),
    ]
    ds = _ds(
        [
            _make_sample(
                "S1", "P1", "دل شاد و خوش", "दिल-शाद-ओ-ख़ुश", "dil-shād-o-ḳhush", boundaries=gold_b
            )
        ]
    )
    preds = PredictionSet(
        baseline_id="cmp_err",
        predictions=[
            PredictionItem(
                sample_id="S1",
                predicted_devanagari="दिल-ए-शाद-ओ-ख़ुश",
                predicted_roman="dil-e-shād-o-ḳhush",
                predicted_boundaries=pred_b,
            )
        ],
    )
    r = evaluate_predictions(ds, preds)
    assert r.grammatical.compound_accuracy.value == 0.0
    assert r.grammatical.atf_accuracy.value == 1.0
    assert r.structural.written_conjunction_preservation.value == 1.0
    assert r.error_counts[ErrorCategory.E07_INCORRECT_COMPOUND_BOUNDARY.value] == 1


def test_8_9_10_nuqta_nasalisation_and_long_vowel_errors() -> None:
    ds = _ds([_make_sample("S1", "P1", "خوں", "ख़ूँ", "ḳhūñ")])
    preds = PredictionSet(
        baseline_id="diac_err",
        predictions=[
            PredictionItem(sample_id="S1", predicted_devanagari="खूं", predicted_roman="khun")
        ],
    )
    r = evaluate_predictions(ds, preds)
    assert r.orthographic.nuqta_preservation.value == 0.0
    assert r.phonological.nasalisation_preservation.value == 0.0
    assert r.orthographic.roman_diacritic_preservation.value == 0.0
    assert r.error_counts[ErrorCategory.E09_NUQTA_LOSS.value] == 1
    assert r.error_counts[ErrorCategory.E04_INCORRECT_NASALISATION.value] == 1
    assert r.error_counts[ErrorCategory.E12_ROMAN_DIACRITIC_LOSS.value] == 1


def test_11_12_approved_vs_unapproved_double_vowel_and_13_retroflex_and_14_dot() -> None:
    ds = _ds([_make_sample("S1", "P1", "ڈوب وجہ", "डूब वजह", "Duub vaj.h")])
    preds = PredictionSet(
        baseline_id="equiv",
        predictions=[
            PredictionItem(
                sample_id="S1", predicted_devanagari="डूब वजह", predicted_roman="ḍūb vaj.h"
            )
        ],
    )
    # Without approval: exact AND variant fail
    r_strict = evaluate_predictions(ds, preds, config=EvaluationConfig())
    assert r_strict.orthographic.exact_sher_match_roman.value == 0.0
    assert r_strict.phonological.accepted_variant_match_roman.value == 0.0

    # With approved double-vowel + retroflex-case equivalences: exact still fails, variant passes!
    r_equiv = evaluate_predictions(
        ds,
        preds,
        config=EvaluationConfig(
            allow_approved_double_vowel_equivalence=True,
            allow_approved_retroflex_case_equivalence=True,
        ),
    )
    assert r_equiv.orthographic.exact_sher_match_roman.value == 0.0
    assert r_equiv.phonological.accepted_variant_match_roman.value == 1.0


def test_15_script_leakage_detected() -> None:
    ds = _ds([_make_sample("S1", "P1", "جنبش", "जुम्बिश", "jumbish")])
    preds = PredictionSet(
        baseline_id="leak",
        predictions=[
            PredictionItem(sample_id="S1", predicted_devanagari="جنبش", predicted_roman="jumbish")
        ],
    )
    r = evaluate_predictions(ds, preds)
    assert r.orthographic.devanagari_script_compliance.value == 0.0
    assert r.structural.unexpected_script_leakage.value == 1.0
    assert r.error_counts[ErrorCategory.E13_SCRIPT_LEAKAGE.value] == 1


def test_16_duplicate_source_ids_rejected() -> None:
    s1 = _make_sample("DUP", "P1", "دل", "दिल", "dil")
    s2 = _make_sample("DUP", "P2", "جان", "जान", "jān")
    with pytest.raises(ValidationError, match="Duplicate sample_id"):
        _ds([s1, s2])


def test_17_18_19_20_missing_invalid_empty_and_abstained_predictions() -> None:
    ds = _ds(
        [
            _make_sample("S1", "P1", "دل", "दिल", "dil"),
            _make_sample("S2", "P2", "جان", "जान", "jān"),
            _make_sample("S3", "P3", "شب", "शब", "shab"),
            _make_sample("S4", "P4", "روز", "रोज़", "roz"),
        ]
    )
    preds = PredictionSet(
        baseline_id="outcomes",
        predictions=[
            PredictionItem(sample_id="S2", status=PredictionStatus.INVALID),
            PredictionItem(
                sample_id="S3",
                status=PredictionStatus.OK,
                predicted_devanagari="",
                predicted_roman="",
            ),
            PredictionItem(sample_id="S4", status=PredictionStatus.ABSTAINED),
        ],
    )
    r = evaluate_predictions(ds, preds)
    assert r.eligible_examples == 4
    assert r.uncertainty.missing_count == 1
    assert r.uncertainty.invalid_count == 1
    assert r.uncertainty.abstained_count == 1
    assert r.uncertainty.coverage.value == pytest.approx(0.25)
    assert r.uncertainty.selective_accuracy.value == pytest.approx(0.0)
    assert r.uncertainty.end_to_end_accuracy.value == pytest.approx(0.0)


def test_21_multiple_accepted_readings_and_24_missing_gold() -> None:
    s_ok = _make_sample(
        "S1", "P1", "محبت", "मोहब्बत", "mohabbat", accepted_roman_variants=["muhabbat"]
    )
    s_no_gold = _make_sample("S2", "P2", "دل", None, None)
    ds = _ds([s_ok, s_no_gold])
    preds = PredictionSet(
        baseline_id="vars",
        predictions=[
            PredictionItem(
                sample_id="S1", predicted_devanagari="मोहब्बत", predicted_roman="muhabbat"
            )
        ],
    )
    r = evaluate_predictions(ds, preds)
    assert r.eligible_examples == 1
    assert r.uncertainty.missing_gold_count == 1
    assert r.phonological.accepted_variant_match_roman.value == 1.0


def test_22_non_bmp_alignment_and_23_cross_line_boundary_rejected() -> None:
    raw = "📖 دل"
    tok = SourceToken(
        token_id="t1",
        line_id="L1",
        span=CodePointSpan(start=2, end=4),
        raw_surface="دل",
        lookup_key="دل",
    )
    cand = ReadingCandidate(
        candidate_id="c1", phonemic_reading="dil", devanagari="दिल", roman="dil"
    )
    misra = MisraIR(line_id="L1", raw_text=raw, tokens=[tok], candidates=[cand])
    sher = SherIR(sher_id="SH1", raw_text=raw, lines=[misra])
    assert sher.reconstruct_raw_text() == raw

    with pytest.raises(ValidationError, match="cross-line"):
        MisraIR(
            line_id="L1",
            raw_text="دل",
            tokens=[
                SourceToken(
                    token_id="t1",
                    line_id="L1",
                    span=CodePointSpan(start=0, end=2),
                    raw_surface="دل",
                    lookup_key="دل",
                )
            ],
            boundaries=[
                BoundaryLink(
                    boundary_id="b1",
                    line_id="L1",
                    from_token_id="t1",
                    to_token_id="t_other_line",
                    boundary_type=BoundaryType.IZAFAT,
                )
            ],
        )


def test_25_26_duplicates_and_poem_level_split_leakage() -> None:
    s1 = _make_sample(
        "S1", "POEM_A", "دل شاد", "दिल-शाद", "dil-shād", split=HarfBenchSplit.DEVELOPMENT
    )
    s2 = _make_sample(
        "S2", "POEM_A", "شب خوش", "शब ख़ुश", "shab ḳhush", split=HarfBenchSplit.HELD_OUT_TEST
    )
    s3 = _make_sample(
        "S3", "POEM_B", "دل شاد", "दिल-शाद", "dil-shād", split=HarfBenchSplit.HELD_OUT_TEST
    )
    ds = _ds([s1, s2, s3])

    audit = audit_dataset_splits(ds, dev_fixture_texts=["دل شاد"])
    assert audit.has_leakage is True
    assert audit.poem_group_split_leaks == {"POEM_A": ["development", "held_out_test"]}
    assert audit.exact_duplicate_groups == [["S1", "S3"]]
    assert audit.dev_fixture_overlaps == ["S3"]

    re_split = assign_group_splits(ds, held_out_fraction=0.5, seed="seed1")
    re_audit = audit_dataset_splits(re_split)
    assert re_audit.poem_group_split_leaks == {}


def test_review_tsv_export_import_formula_safety(tmp_path: Path) -> None:
    assert neutralise_spreadsheet_cell("=SUM(A1:A2)") == "'=SUM(A1:A2)"
    ds = _ds(
        [_make_sample("S1", "P1", "دل", "दिल", "dil", status=HarfBenchReviewStatus.NEEDS_REVIEW)]
    )
    tsv = tmp_path / "review.tsv"
    assert export_review_tsv(ds, tsv) == 1
    assert tsv.read_bytes().startswith(b"\xef\xbb\xbf")  # UTF-8 BOM

    updated_tsv = tsv.read_text(encoding="utf-8-sig").replace("NEEDS_REVIEW", "ACCEPTED")
    tsv.write_text(updated_tsv, encoding="utf-8-sig")
    updated, summary = import_review_tsv(ds, tsv, reviewer_id="owner")
    assert summary["samples_approved"] == 1
    assert updated.samples[0].is_human_approved is True


def test_cli_synthetic_end_to_end(tmp_path: Path) -> None:
    json_out = tmp_path / "report.json"
    md_out = tmp_path / "report.md"
    rc = cli_main(
        [
            "evaluate",
            "--dataset",
            str(SYN_DATASET),
            "--predictions",
            str(SYN_PREDS),
            "--json-out",
            str(json_out),
            "--md-out",
            str(md_out),
        ]
    )
    assert rc == 0
    payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert payload["is_synthetic_run"] is True
    assert payload["eligible_examples"] == 2
    assert "Synthetic run" in md_out.read_text(encoding="utf-8")


@pytest.mark.skipif(
    not PRIVATE_LINES.exists(),
    reason="Private Harf_Reference pack absent (expected in clean CI).",
)
def test_27_private_adapter_integrity_and_unreviewed_status() -> None:
    ds = load_private_reference_dataset(PRIVATE_LINES)
    assert len(ds.samples) == 57
    assert sum(len(s.misras) for s in ds.samples) == 114
    assert sum(1 for s in ds.samples if s.is_human_approved) == 0
    s07 = next(s for s in ds.samples if s.sample_id == "S07-C01")
    assert s07.annotation_status == HarfBenchReviewStatus.NEEDS_REVIEW
    assert "manual_reading_check" in s07.misras[0].review_flags
