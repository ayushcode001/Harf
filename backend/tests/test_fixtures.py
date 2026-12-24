"""Integrity tests for UTF-8 development fixtures and original Urdu preservation."""

import json
import unicodedata
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEV_FIXTURE_PATH = PROJECT_ROOT / "data" / "fixtures" / "dev_sher.json"

EXPECTED_URDU = "کیا وجہ کہیں خوں شدن دل کی پیارے\nدیکھو تو ہو آئینے میں تم جنبش لب کو"
EXPECTED_DEVANAGARI = "क्या वजह कहें ख़ूँ-शुदन-ए-दिल की पियारे\nदेखो तो हो आईने में तुम जुम्बिश-ए-लब को"
EXPECTED_ROMAN = (
    "kyā vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre\ndekho to ho ā.īne meñ tum jumbish-e-lab ko"
)


def test_dev_sher_fixture_utf8_exact_match() -> None:
    raw_bytes = DEV_FIXTURE_PATH.read_bytes()
    data = json.loads(raw_bytes.decode("utf-8"))

    assert data["fixture_id"] == "dev_sher_001"
    assert data["split"] == "development"
    assert data["is_held_out_benchmark"] is False

    assert data["input_urdu"] == EXPECTED_URDU
    assert data["expected_devanagari"] == EXPECTED_DEVANAGARI
    assert data["expected_roman_urdu"] == EXPECTED_ROMAN


def test_dev_sher_preserves_misra_boundaries_and_original_text() -> None:
    data = json.loads(DEV_FIXTURE_PATH.read_text(encoding="utf-8"))

    urdu_lines = data["input_urdu"].split("\n")
    deva_lines = data["expected_devanagari"].split("\n")
    roman_lines = data["expected_roman_urdu"].split("\n")

    assert len(urdu_lines) == 2
    assert len(deva_lines) == 2
    assert len(roman_lines) == 2

    # Ensure line records reconstruct the exact original Urdu string without mutation.
    reconstructed = "\n".join(line["urdu"] for line in data["lines"])
    assert reconstructed == data["input_urdu"]
    # Verify non-ASCII Perso-Arabic characters and diacritics are retained.
    assert unicodedata.bidirectional(urdu_lines[0][0]) in {"AL", "R"}
    assert "ḳhūñ-shudan-e-dil" in data["expected_roman_urdu"]
    assert "jumbish-e-lab" in data["expected_roman_urdu"]
