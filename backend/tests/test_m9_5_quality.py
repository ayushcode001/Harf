"""Offline unit & regression tests for M9.5 quality, pronunciation & OCR review fixes."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.engine.compact_selector import validate_compact_response
from app.linguistics.lexical_store import LexicalStore
from app.linguistics.renderer import render_vocalised_token
from app.linguistics.renderers import render_devanagari, render_roman
from app.linguistics.roman_normalizer import canonicalize_roman_line, canonicalize_roman_token
from app.ocr.layout import reconstruct_poetry_layout
from app.ocr.ocr_review import (
    check_radif_consistency,
    flag_dot_confusion_candidates,
    suggest_word_boundary_fixes,
)
from app.ocr.schemas import BoundingBox, OcrBlock
from app.schemas.ir import (
    BoundaryLink,
    BoundaryType,
    CodePointSpan,
    DecisionSource,
    MisraIR,
    ReadingCandidate,
    SherIR,
    SourceToken,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("xud", "ḳhud"),
        ("śor", "shor"),
        ("xuśī", "ḳhushī"),
        ("riśta", "rishta"),
        ("xūśbū", "ḳhūshbū"),
        ("rūhõ", "rūhoñ"),
        ("cāhtī", "chāhtī"),
        ("āñkhõ", "āñkhoñ"),
        ("ġham", "ġham"),
        ("ġam", "ġham"),
        ("imtiḥāñ", "imtihāñ"),
        ("navāḥ", "navāh"),
        ("raṅg", "rang"),
        ("’umr", "umr"),
        ("tavaqqo'", "tavaqqo"),
        ("'ġhālib'", "'ġhālib'"),
        ("vaj.h", "vaj.h"),
        ("ā.īne", "ā.īne"),
    ],
)
def test_canonicalize_roman_token_and_idempotence(raw: str, expected: str) -> None:
    out = canonicalize_roman_token(raw)
    assert out == expected
    assert canonicalize_roman_token(out) == out  # Strictly idempotent!


def test_canonicalize_roman_line_preserves_connectors() -> None:
    line = "dil meñ vo śor na āñkhõ meñ vo ġham"
    assert canonicalize_roman_line(line) == "dil meñ vo shor na āñkhoñ meñ vo ġham"


@pytest.mark.parametrize(
    ("vocalised", "expected_dev", "expected_rom"),
    [
        ("رَہْتی", "रहती", "rahtī"),
        ("رَہْتا", "रहता", "rahtā"),
        ("بولْتی", "बोलती", "boltī"),
        ("چاہْتی", "चाहती", "chāhtī"),
        ("ٹَھہَرْتی", "ठहरती", "ṭhahartī"),
        ("پِھرْ", "फिर", "phir"),
        ("بَیاں", "बयाँ", "bayāñ"),
        # Genuine Perso-Arabic conjuncts must remain intact!
        ("فَصْل", "फ़स्ल", "fasl"),
        ("ہِجْر", "हिज्र", "hijr"),
        ("عُمْر", "उम्र", "umr"),
        ("زُلْف", "ज़ुल्फ़", "zulf"),
        ("عِشْق", "इश्क़", "ishq"),
    ],
)
def test_render_vocalised_token_natural_devanagari(
    vocalised: str, expected_dev: str, expected_rom: str
) -> None:
    d_out, r_out = render_vocalised_token(vocalised)
    assert d_out == expected_dev
    assert r_out == expected_rom


def test_vowel_final_izafat_deduplicates_connector() -> None:
    t1 = SourceToken(
        token_id="L1_t1",
        line_id="L1",
        raw_surface="صدائے",
        lookup_key="صدائے",
        span=CodePointSpan(start=0, end=5),
        candidate_ids=["c1"],
        selected_candidate_id="c1",
    )
    t2 = SourceToken(
        token_id="L1_t2",
        line_id="L1",
        raw_surface="دل",
        lookup_key="دل",
        span=CodePointSpan(start=6, end=8),
        candidate_ids=["c2"],
        selected_candidate_id="c2",
    )
    c1 = ReadingCandidate(
        candidate_id="c1",
        phonemic_reading="ṣadāe",
        devanagari="सदाए",
        roman="sadāe",
        source=DecisionSource.LEXICON,
    )
    c2 = ReadingCandidate(
        candidate_id="c2",
        phonemic_reading="dil",
        devanagari="दिल",
        roman="dil",
        source=DecisionSource.LEXICON,
    )
    link = BoundaryLink(
        boundary_id="L1_b1",
        line_id="L1",
        from_token_id="L1_t1",
        to_token_id="L1_t2",
        boundary_type=BoundaryType.IZAFAT,
        decision_source=DecisionSource.EXPLICIT_MARK,
    )
    sher = SherIR(
        sher_id="S1",
        raw_text="صدائے دل",
        lines=[
            MisraIR(
                line_id="L1",
                raw_text="صدائے دل",
                tokens=[t1, t2],
                candidates=[c1, c2],
                boundaries=[link],
            )
        ],
    )
    deva, _ = render_devanagari(sher)
    roman, _ = render_roman(sher)
    assert deva == "सदा-ए-दिल"
    assert roman == "sadā-e-dil"


def test_compact_selector_autolocks_single_candidate_token() -> None:
    r_vals, b_vals, warns = validate_compact_response(
        '{"r":[0,1],"b":["S"]}',
        expected_r_len=2,
        expected_b_len=1,
        cand_counts=[2, 1],
    )
    assert r_vals == [0, 0]
    assert b_vals == [BoundaryType.SPACE]
    assert warns == []


def test_compact_selector_accepts_source_addressed_r_dict() -> None:
    r_vals, b_vals, warns = validate_compact_response(
        '{"r":{"2":1},"b":["S","I"]}',
        expected_r_len=3,
        expected_b_len=2,
        cand_counts=[1, 0, 2],
    )
    assert r_vals == [0, -1, 1]
    assert b_vals == [BoundaryType.SPACE, BoundaryType.IZAFAT]
    assert warns == []


def test_layout_flags_top_parenthesised_dedication() -> None:
    blocks = [
        OcrBlock(
            block_id="b1",
            text="(مثال کے لئے)\nپہلا مصرع\nدوسرا مصرع",
            raw_order=0,
            reading_order=0,
            bbox=BoundingBox(x=0, y=0, width=200, height=120),
        )
    ]
    lay = reconstruct_poetry_layout(blocks, page_height=200)
    assert len(lay.excluded_lines) == 1
    assert lay.excluded_lines[0].role == "dedication"
    assert "مثال" not in lay.reconstructed_text
    assert len([ln for ln in lay.lines if ln.role == "poetry_line"]) == 2


def test_seed_lexicon_preserves_poetic_homograph_contrasts() -> None:
    store = LexicalStore(":memory:")
    store.load_seed_json(
        Path(__file__).resolve().parents[2] / "data" / "lexicon" / "seed_urdu_lexicon.json"
    )
    assert {r.roman for r in store.lookup("میں")} >= {"maiñ", "meñ"}
    assert {r.roman for r in store.lookup("کہیں")} >= {"kahīñ", "kaheñ"}
    assert {r.roman for r in store.lookup("مرے")} >= {"mire", "mare"}
    assert {r.roman for r in store.lookup("تری")} >= {"tirī", "tarī"}
    assert {r.roman for r in store.lookup("اسے")} >= {"use", "ise"}
    assert {r.roman for r in store.lookup("ہوا")} >= {"huā", "havā"}


def test_ocr_review_helpers_synthetic() -> None:
    store = LexicalStore(":memory:")
    store.load_seed_json(
        Path(__file__).resolve().parents[2] / "data" / "lexicon" / "seed_urdu_lexicon.json"
    )
    # Synthetic word-boundary split error: دلل ب -> دل لب
    sugg = suggest_word_boundary_fixes(["دلل ب"], store)
    assert len(sugg) == 1
    assert sugg[0].suggested_pair == ("دل", "لب")

    # Dot-confusion advisory flag (never mutates).
    dots = flag_dot_confusion_candidates(["بجا"], store)
    assert dots == [] or any("بچا" in d.alternatives for d in dots)

    # Radif detection positive & negative cases.
    ghazal = [
        "الف ب ج رہتی ہے",
        "د ہ و رہتی ہے",
        "ز ح ط",
        "ی ک ل رہتی ہے",
    ]
    rep = check_radif_consistency(ghazal)
    assert rep.detected_radif == "رہتی ہے"
    assert len(rep.matching_line_indices) == 3

    nazm = ["پہلی سطر", "دوسری بات", "تیسری شام", "چوتھی صبح"]
    assert check_radif_consistency(nazm).detected_radif is None
