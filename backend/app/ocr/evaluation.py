"""Deterministic OCR evaluation metrics (CER, WER, diacritic retention, error buckets)."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

DIACRITIC_CODEPOINTS: dict[str, str] = {
    "\u064e": "zabar",
    "\u0650": "zer",
    "\u064f": "pesh",
    "\u0651": "tashdid",
    "\u0654": "hamza_above",
    "\u0655": "hamza_below",
    "\u0658": "noon_ghunna_mark",
    "\u0614": "takhallus",
    "\u06ba": "noon_ghunna_letter",
}


def levenshtein_distance(seq_a: list[str] | str, seq_b: list[str] | str) -> int:
    """Compute exact Levenshtein edit distance without external dependencies."""
    if len(seq_a) < len(seq_b):
        seq_a, seq_b = seq_b, seq_a
    if len(seq_b) == 0:
        return len(seq_a)
    prev = list(range(len(seq_b) + 1))
    for i, item_a in enumerate(seq_a, start=1):
        curr = [i]
        for j, item_b in enumerate(seq_b, start=1):
            cost = 0 if item_a == item_b else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def normalize_for_eval(text: str) -> str:
    """Light Unicode NFC + whitespace normalisation (keeps distinct Urdu letters intact)."""
    nfc = unicodedata.normalize("NFC", text)
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in nfc.splitlines()]
    return "\n".join(ln for ln in lines if ln)


@dataclass(frozen=True)
class OcrMetrics:
    """Objective OCR-vs-reference metrics reported for M9 evaluation."""

    cer_exact: float | None
    cer_normalized: float | None
    wer_exact: float | None
    wer_normalized: float | None
    ref_chars: int
    hyp_chars: int
    ref_words: int
    hyp_words: int
    ref_lines: int
    hyp_lines: int
    line_count_diff: int
    diacritic_counts_ref: dict[str, int]
    diacritic_counts_hyp: dict[str, int]
    diacritics_retained_ratio: float | None


def count_diacritics(text: str) -> dict[str, int]:
    """Count key Urdu orthographic/poetic marks in text."""
    counts = {label: 0 for label in DIACRITIC_CODEPOINTS.values()}
    for ch in text:
        label = DIACRITIC_CODEPOINTS.get(ch)
        if label:
            counts[label] += 1
    return counts


def compute_ocr_metrics(reference: str, hypothesis: str) -> OcrMetrics:
    """Compute exact and lightly-normalised CER/WER plus diacritic & line counts."""
    ref_norm = normalize_for_eval(reference)
    hyp_norm = normalize_for_eval(hypothesis)

    ref_words_exact = reference.split()
    hyp_words_exact = hypothesis.split()
    ref_words_norm = ref_norm.split()
    hyp_words_norm = hyp_norm.split()

    cer_exact = (
        round(levenshtein_distance(reference, hypothesis) / len(reference), 4)
        if reference
        else None
    )
    cer_norm = (
        round(levenshtein_distance(ref_norm, hyp_norm) / len(ref_norm), 4) if ref_norm else None
    )
    wer_exact = (
        round(levenshtein_distance(ref_words_exact, hyp_words_exact) / len(ref_words_exact), 4)
        if ref_words_exact
        else None
    )
    wer_norm = (
        round(levenshtein_distance(ref_words_norm, hyp_words_norm) / len(ref_words_norm), 4)
        if ref_words_norm
        else None
    )

    ref_lines = len([ln for ln in reference.splitlines() if ln.strip()])
    hyp_lines = len([ln for ln in hypothesis.splitlines() if ln.strip()])

    ref_d = count_diacritics(reference)
    hyp_d = count_diacritics(hypothesis)
    total_ref_d = sum(ref_d.values())
    if total_ref_d > 0:
        matched = sum(min(ref_d[k], hyp_d[k]) for k in ref_d)
        retained_ratio: float | None = round(matched / total_ref_d, 4)
    else:
        retained_ratio = None

    return OcrMetrics(
        cer_exact=cer_exact,
        cer_normalized=cer_norm,
        wer_exact=wer_exact,
        wer_normalized=wer_norm,
        ref_chars=len(reference),
        hyp_chars=len(hypothesis),
        ref_words=len(ref_words_exact),
        hyp_words=len(hyp_words_exact),
        ref_lines=ref_lines,
        hyp_lines=hyp_lines,
        line_count_diff=hyp_lines - ref_lines,
        diacritic_counts_ref=ref_d,
        diacritic_counts_hyp=hyp_d,
        diacritics_retained_ratio=retained_ratio,
    )


def attribute_error(
    *,
    ocr_cer: float | None,
    line_count_diff: int,
    translit_matches_on_gold_urdu: bool | None,
) -> str:
    """Classify a sample failure into an explicit root-cause bucket."""
    if line_count_diff != 0 and (ocr_cer is not None and ocr_cer <= 0.05):
        return "layout_error"
    if ocr_cer is not None and ocr_cer > 0.02:
        if translit_matches_on_gold_urdu is False:
            return "ocr_and_transliteration_error"
        return "ocr_error"
    if translit_matches_on_gold_urdu is False:
        return "transliteration_error"
    return "ok"
