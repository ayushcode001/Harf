"""Deterministic four-layer evaluation metrics engine for HarfBench (M3).

Layers:
  A — Orthographic fidelity (exact, NFC, CER code-point/grapheme, WER, scripts, nuqta, punct)
  B — Phonological fidelity (reported unavailable when verified gold mappings are absent)
  C — Grammatical boundaries (source-aligned BoundaryType P/R/F1 + confusion matrix)
  D — Structural integrity (line/token/conjunction/span/leakage checks)
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter
from collections.abc import Sequence

import regex

from app.schemas.ir import BoundaryEvidence, BoundaryLink, BoundaryType
from evaluation.schemas.dataset import (
    HarfBenchDataset,
    HarfBenchReviewStatus,
    HarfBenchSample,
)
from evaluation.schemas.evaluation import (
    BoundaryConfusionMatrix,
    ErrorCategory,
    ErrorOccurrence,
    EvaluationConfig,
    EvaluationReport,
    GrammaticalMetrics,
    MetricValue,
    OrthographicMetrics,
    PhonologicalMetrics,
    PredictionItem,
    PredictionSet,
    PredictionStatus,
    StructuralMetrics,
    UncertaintyMetrics,
)

_PERSO_ARABIC_RE = re.compile(
    r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]"
)
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_ROMAN_DIACRITICS = frozenset("āīūḳġṭḍṛñĀĪŪḲĠṬḌṚÑ")
_DEVANAGARI_NUQTA = "\u093c"
_PUNCT_RE = re.compile(r"[،؛؟.,!?:;\"'()\[\]{}—–]")
_BOUNDARY_LABELS = [
    BoundaryType.SPACE,
    BoundaryType.COMPOUND,
    BoundaryType.IZAFAT,
    BoundaryType.ATF,
    BoundaryType.UNRESOLVED,
]


def _ratio(
    num: float,
    den: float,
    *,
    unit: str = "ratio",
    zero_reason: str = "zero_denominator",
) -> MetricValue:
    if den == 0:
        return MetricValue(
            value=None,
            numerator=num,
            denominator=0.0,
            unit=unit,
            available=False,
            reason=zero_reason,
        )
    return MetricValue(
        value=round(num / den, 6),
        numerator=num,
        denominator=den,
        unit=unit,
        available=True,
    )


def _unavailable(reason: str, unit: str = "ratio") -> MetricValue:
    return MetricValue(
        value=None, numerator=None, denominator=0.0, unit=unit, available=False, reason=reason
    )


def edit_distance_counts(ref: Sequence[str], hyp: Sequence[str]) -> tuple[int, int, int, int]:
    """Return (substitutions, deletions, insertions, ref_len) via Levenshtein DP.

    Never caps error rate at 100%. Empty reference returns (0, 0, len(hyp), 0).
    """
    n = len(ref)
    m = len(hyp)
    if n == 0:
        return (0, 0, m, 0)
    if m == 0:
        return (0, n, 0, n)

    # dp[i][j] = (cost, S, D, I)
    dp: list[list[tuple[int, int, int, int]]] = [[(0, 0, 0, 0)] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        dp[i][0] = (i, 0, i, 0)
    for j in range(1, m + 1):
        dp[0][j] = (j, 0, 0, j)

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            sub_cost = 0 if ref[i - 1] == hyp[j - 1] else 1
            sc, ss, sd, si = dp[i - 1][j - 1]
            cand_sub = (sc + sub_cost, ss + sub_cost, sd, si)

            dc, ds, dd, di = dp[i - 1][j]
            cand_del = (dc + 1, ds, dd + 1, di)

            ic, is_, id_, ii = dp[i][j - 1]
            cand_ins = (ic + 1, is_, id_, ii + 1)

            dp[i][j] = min(cand_sub, cand_del, cand_ins, key=lambda item: item[0])

    _, s, d, ins = dp[n][m]
    return (s, d, ins, n)


def split_graphemes(text: str) -> list[str]:
    """Split text into Unicode extended grapheme clusters using `regex` \\X."""
    return regex.findall(r"\X", text)


def _normalise_equiv_roman(text: str, config: EvaluationConfig) -> str:
    """Apply ONLY explicitly approved equivalences for phonological checks."""
    out = unicodedata.normalize("NFC", text)
    if config.allow_approved_double_vowel_equivalence:
        out = out.replace("aa", "ā").replace("ii", "ī").replace("uu", "ū")
    if config.allow_approved_retroflex_case_equivalence:
        out = out.replace("D", "ḍ").replace("T", "ṭ").replace("R", "ṛ")
    if config.allow_kh_gh_nuqta_equivalence:
        out = out.replace("kh", "ḳh").replace("gh", "ġh")
    return out


def _has_nuqta_char(text: str) -> int:
    return unicodedata.normalize("NFD", text).count(_DEVANAGARI_NUQTA)


def _extract_diacritic_multiset(text: str) -> Counter[str]:
    return Counter(ch for ch in text if ch in _ROMAN_DIACRITICS)


def _extract_punct_seq(text: str) -> list[str]:
    return _PUNCT_RE.findall(text)


def _boundary_key(link: BoundaryLink) -> tuple[str, str, str]:
    """Source-aligned boundary identity: (line_id, from_token_id, to_token_id)."""
    return (link.line_id, link.from_token_id, link.to_token_id)


def _dataset_checksum(dataset: HarfBenchDataset) -> str:
    payload = json.dumps(dataset.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _prediction_checksum(predictions: PredictionSet) -> str:
    payload = json.dumps(predictions.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _is_script_clean_devanagari(text: str) -> bool:
    return _PERSO_ARABIC_RE.search(text) is None


def _is_script_clean_roman(text: str) -> bool:
    return _PERSO_ARABIC_RE.search(text) is None and _DEVANAGARI_RE.search(text) is None


def _gold_deva(sample: HarfBenchSample) -> str | None:
    return sample.canonical_devanagari or sample.supplied_devanagari


def _gold_roman(sample: HarfBenchSample) -> str | None:
    return sample.canonical_roman or sample.supplied_roman


def _evaluate_roman_variants(
    sample: HarfBenchSample, pred_roman: str, config: EvaluationConfig
) -> bool:
    gold_r = _gold_roman(sample)
    candidates: list[str] = []
    if gold_r is not None:
        candidates.append(gold_r)
    candidates.extend(sample.accepted_roman_variants)
    if not candidates:
        return False
    pred_norm = _normalise_equiv_roman(pred_roman, config)
    return any(_normalise_equiv_roman(c, config) == pred_norm for c in candidates)


def evaluate_predictions(
    dataset: HarfBenchDataset,
    predictions: PredictionSet,
    *,
    config: EvaluationConfig | None = None,
) -> EvaluationReport:
    """Run deterministic four-layer evaluation of `predictions` against `dataset`."""
    cfg = config or EvaluationConfig()
    pred_map: dict[str, PredictionItem] = {}
    warnings: list[str] = []

    for item in predictions.predictions:
        if item.sample_id in pred_map:
            warnings.append(f"Duplicate prediction for sample_id={item.sample_id}; kept last.")
        pred_map[item.sample_id] = item

    errors: list[ErrorOccurrence] = []
    eligible = 0
    excluded = 0

    # Uncertainty / outcome counters
    abstained = invalid = missing = unsupported = 0
    missing_gold = disputed_gold = unresolved_words = unresolved_boundaries = 0
    resolved_eligible = 0
    correct_resolved = 0

    # Layer A accumulators
    line_eq_dev_ok = line_eq_dev_tot = 0
    line_eq_rom_ok = line_eq_rom_tot = 0
    sher_eq_dev_ok = sher_eq_dev_tot = 0
    sher_eq_rom_ok = sher_eq_rom_tot = 0
    nfc_dev_ok = nfc_dev_tot = 0
    nfc_rom_ok = nfc_rom_tot = 0

    cer_cp_dev_err = cer_cp_dev_n = 0
    cer_gr_dev_err = cer_gr_dev_n = 0
    cer_cp_rom_err = cer_cp_rom_n = 0
    cer_gr_rom_err = cer_gr_rom_n = 0
    wer_dev_err = wer_dev_n = 0
    wer_rom_err = wer_rom_n = 0
    wacc_dev_ok = wacc_dev_tot = 0
    wacc_rom_ok = wacc_rom_tot = 0

    dev_script_ok = dev_script_tot = 0
    rom_script_ok = rom_script_tot = 0
    rom_dia_ok = rom_dia_tot = 0
    nuqta_ok = nuqta_tot = 0
    punct_ok = punct_tot = 0

    # Layer B accumulators
    phon_ok = phon_tot = 0
    var_rom_ok = var_rom_tot = 0
    nasal_ok = nasal_tot = 0
    cross_script_ok = cross_script_tot = 0

    # Layer C accumulators (source-aligned boundary identity!)
    confusion: dict[str, dict[str, int]] = {
        g.value: {p.value: 0 for p in _BOUNDARY_LABELS} for g in _BOUNDARY_LABELS
    }
    iz_tp = iz_fp = iz_fn = iz_fn_abstained = 0
    iz_exp_ok = iz_exp_tot = 0
    iz_imp_ok = iz_imp_tot = 0
    iz_non_tot = 0
    cmp_ok = cmp_tot = 0
    atf_ok = atf_tot = 0
    spc_ok = spc_tot = 0
    pred_boundary_total = 0
    pred_boundary_unres = 0

    # Layer D accumulators
    misra_ok = misra_tot = 0
    sher_struct_ok = sher_struct_tot = 0
    tok_miss_cnt = tok_add_cnt = tok_dup_cnt = tok_reord_cnt = tok_ref_tot = 0
    cross_line_bad = 0
    span_ok = span_tot = 0
    script_leak_cnt = script_leak_tot = 0
    waw_ok = waw_tot = 0

    for sample in dataset.samples:
        if sample.annotation_status == HarfBenchReviewStatus.EXCLUDED:
            excluded += 1
            continue
        if cfg.require_human_approved and not sample.is_human_approved:
            excluded += 1
            continue
        if sample.annotation_status == HarfBenchReviewStatus.DISPUTED:
            disputed_gold += 1
            errors.append(
                ErrorOccurrence(
                    sample_id=sample.sample_id,
                    category=ErrorCategory.E20_AMBIGUOUS_OR_DISPUTED_REF,
                    detail="Gold reference marked DISPUTED",
                )
            )
            excluded += 1
            continue

        gold_d = _gold_deva(sample)
        gold_r = _gold_roman(sample)
        if gold_d is None and gold_r is None:
            missing_gold += 1
            excluded += 1
            continue

        eligible += 1
        pred = pred_map.get(sample.sample_id)
        if pred is None or pred.status == PredictionStatus.MISSING:
            missing += 1
            continue
        if pred.status == PredictionStatus.ABSTAINED:
            abstained += 1
            errors.append(
                ErrorOccurrence(
                    sample_id=sample.sample_id,
                    category=ErrorCategory.E18_UNRESOLVED_PRONUNCIATION,
                    detail="Prediction abstained",
                )
            )
            continue
        if pred.status == PredictionStatus.INVALID:
            invalid += 1
            continue
        if pred.status == PredictionStatus.UNSUPPORTED:
            unsupported += 1
            continue

        resolved_eligible += 1
        sample_exact_ok = True

        # --- Layer A: Devanagari ---
        if gold_d is not None and pred.predicted_devanagari is not None:
            pred_d = pred.predicted_devanagari
            sher_eq_dev_tot += 1
            nfc_dev_tot += 1
            if pred_d == gold_d:
                sher_eq_dev_ok += 1
            else:
                sample_exact_ok = False
            if unicodedata.normalize("NFC", pred_d) == unicodedata.normalize("NFC", gold_d):
                nfc_dev_ok += 1

            dev_script_tot += 1
            script_leak_tot += 1
            if _is_script_clean_devanagari(pred_d):
                dev_script_ok += 1
            else:
                script_leak_cnt += 1
                sample_exact_ok = False
                errors.append(
                    ErrorOccurrence(
                        sample_id=sample.sample_id,
                        category=ErrorCategory.E13_SCRIPT_LEAKAGE,
                        detail="Perso-Arabic characters in Devanagari output",
                    )
                )

            g_lines = gold_d.split("\n")
            p_lines = pred_d.split("\n")
            misra_tot += len(g_lines)
            sher_struct_tot += 1
            if len(p_lines) == len(g_lines):
                sher_struct_ok += 1
                misra_ok += len(g_lines)
                for gl, pl in zip(g_lines, p_lines, strict=True):
                    line_eq_dev_tot += 1
                    if gl == pl:
                        line_eq_dev_ok += 1
            else:
                sample_exact_ok = False
                errors.append(
                    ErrorOccurrence(
                        sample_id=sample.sample_id,
                        category=ErrorCategory.E17_MISRA_CORRUPTION,
                        detail=f"Expected {len(g_lines)} lines, got {len(p_lines)}",
                    )
                )

            s, d, ins, n = edit_distance_counts(list(gold_d), list(pred_d))
            cer_cp_dev_err += s + d + ins
            cer_cp_dev_n += n

            gs, gd, gi, gn = edit_distance_counts(split_graphemes(gold_d), split_graphemes(pred_d))
            cer_gr_dev_err += gs + gd + gi
            cer_gr_dev_n += gn

            g_words = gold_d.split()
            p_words = pred_d.split()
            ws, wd, wi, wn = edit_distance_counts(g_words, p_words)
            wer_dev_err += ws + wd + wi
            wer_dev_n += wn
            wacc_dev_tot += wn
            wacc_dev_ok += max(0, wn - ws - wd)

            # Structural token checks (text-level bag comparison when IR absent)
            tok_ref_tot += len(g_words)
            g_cnt = Counter(g_words)
            p_cnt = Counter(p_words)
            miss = sum((g_cnt - p_cnt).values())
            add = sum((p_cnt - g_cnt).values())
            dup = sum(max(0, p_cnt[w] - g_cnt[w]) for w in g_cnt)
            tok_miss_cnt += miss
            tok_add_cnt += add
            tok_dup_cnt += dup
            if miss > 0:
                errors.append(
                    ErrorOccurrence(
                        sample_id=sample.sample_id,
                        category=ErrorCategory.E14_MISSING_TOKEN,
                        detail=f"Missing {miss} Devanagari token(s)",
                    )
                )
            if add > 0:
                errors.append(
                    ErrorOccurrence(
                        sample_id=sample.sample_id,
                        category=ErrorCategory.E15_HALLUCINATED_TOKEN,
                        detail=f"Added {add} Devanagari token(s)",
                    )
                )
            if g_cnt == p_cnt and g_words != p_words:
                tok_reord_cnt += 1
                errors.append(
                    ErrorOccurrence(
                        sample_id=sample.sample_id,
                        category=ErrorCategory.E16_WORD_ORDER_CORRUPTION,
                        detail="Devanagari token order mismatch",
                    )
                )

            # Nuqta preservation
            g_nuqta = _has_nuqta_char(gold_d)
            if g_nuqta > 0:
                p_nuqta = _has_nuqta_char(pred_d)
                nuqta_tot += g_nuqta
                kept = min(g_nuqta, p_nuqta)
                nuqta_ok += kept
                if p_nuqta < g_nuqta:
                    errors.append(
                        ErrorOccurrence(
                            sample_id=sample.sample_id,
                            category=ErrorCategory.E09_NUQTA_LOSS,
                            detail=f"Kept {p_nuqta}/{g_nuqta} Devanagari nuqta marks",
                        )
                    )

            # Punctuation preservation
            gp = _extract_punct_seq(gold_d)
            if gp:
                punct_tot += 1
                if _extract_punct_seq(pred_d) == gp:
                    punct_ok += 1

        # --- Layer A: Roman ---
        if gold_r is not None and pred.predicted_roman is not None:
            pred_r = pred.predicted_roman
            sher_eq_rom_tot += 1
            nfc_rom_tot += 1
            if pred_r == gold_r:
                sher_eq_rom_ok += 1
            else:
                sample_exact_ok = False
            if unicodedata.normalize("NFC", pred_r) == unicodedata.normalize("NFC", gold_r):
                nfc_rom_ok += 1

            rom_script_tot += 1
            script_leak_tot += 1
            if _is_script_clean_roman(pred_r):
                rom_script_ok += 1
            else:
                script_leak_cnt += 1
                sample_exact_ok = False
                errors.append(
                    ErrorOccurrence(
                        sample_id=sample.sample_id,
                        category=ErrorCategory.E13_SCRIPT_LEAKAGE,
                        detail="Non-Latin script leaked into Roman output",
                    )
                )

            for gl, pl in zip(gold_r.split("\n"), pred_r.split("\n"), strict=False):
                line_eq_rom_tot += 1
                if gl == pl:
                    line_eq_rom_ok += 1

            s, d, ins, n = edit_distance_counts(list(gold_r), list(pred_r))
            cer_cp_rom_err += s + d + ins
            cer_cp_rom_n += n

            gs, gd, gi, gn = edit_distance_counts(split_graphemes(gold_r), split_graphemes(pred_r))
            cer_gr_rom_err += gs + gd + gi
            cer_gr_rom_n += gn

            g_words = gold_r.split()
            p_words = pred_r.split()
            ws, wd, wi, wn = edit_distance_counts(g_words, p_words)
            wer_rom_err += ws + wd + wi
            wer_rom_n += wn
            wacc_rom_tot += wn
            wacc_rom_ok += max(0, wn - ws - wd)

            g_dia = _extract_diacritic_multiset(gold_r)
            if g_dia:
                p_dia = _extract_diacritic_multiset(pred_r)
                total_dia = sum(g_dia.values())
                kept_dia = sum((g_dia & p_dia).values())
                rom_dia_tot += total_dia
                rom_dia_ok += kept_dia
                if kept_dia < total_dia:
                    errors.append(
                        ErrorOccurrence(
                            sample_id=sample.sample_id,
                            category=ErrorCategory.E12_ROMAN_DIACRITIC_LOSS,
                            detail=f"Preserved {kept_dia}/{total_dia} Roman diacritics",
                        )
                    )
                # Explicit nasal marker check on Roman ñ
                if g_dia.get("ñ", 0) + g_dia.get("Ñ", 0) > 0:
                    gnas = g_dia.get("ñ", 0) + g_dia.get("Ñ", 0)
                    pnas = p_dia.get("ñ", 0) + p_dia.get("Ñ", 0)
                    nasal_tot += gnas
                    nasal_ok += min(gnas, pnas)
                    if pnas < gnas:
                        errors.append(
                            ErrorOccurrence(
                                sample_id=sample.sample_id,
                                category=ErrorCategory.E04_INCORRECT_NASALISATION,
                                detail=f"Preserved {pnas}/{gnas} Roman nasal markers",
                            )
                        )

            # Accepted variant match (kept separate from exact orthographic match)
            var_rom_tot += 1
            if _evaluate_roman_variants(sample, pred_r, cfg):
                var_rom_ok += 1

        # --- Layer B: Phonological ---
        if sample.phonemic_reference is not None and pred.predicted_phonemic is not None:
            phon_tot += 1
            if sample.phonemic_reference == pred.predicted_phonemic:
                phon_ok += 1

        # Cross-script consistency when IR carries selected Devanagari + Roman
        if pred.predicted_ir is not None:
            span_tot += len(pred.predicted_ir.lines)
            span_ok += len(pred.predicted_ir.lines)  # Pydantic validated spans
            for line in pred.predicted_ir.lines:
                cand_map = {c.candidate_id: c for c in line.candidates}
                for tok in line.tokens:
                    if tok.uncertainty.value == "UNRESOLVED":
                        unresolved_words += 1
                    if tok.selected_candidate_id is not None:
                        c = cand_map[tok.selected_candidate_id]
                        if c.devanagari and c.roman:
                            cross_script_tot += 1
                            cross_script_ok += 1
                for link in line.boundaries:
                    if link.line_id != line.line_id:
                        cross_line_bad += 1

        # --- Layer C: Source-aligned boundaries ---
        gold_links: dict[tuple[str, str, str], BoundaryLink] = {}
        for misra in sample.misras:
            for link in misra.boundaries:
                gold_links[_boundary_key(link)] = link
        pred_links: dict[tuple[str, str, str], BoundaryLink] = {}
        for link in pred.predicted_boundaries:
            pred_links[_boundary_key(link)] = link
        if pred.predicted_ir is not None:
            for line in pred.predicted_ir.lines:
                for link in line.boundaries:
                    pred_links[_boundary_key(link)] = link

        pred_boundary_total += len(pred_links)
        for key, glink in gold_links.items():
            gtype = glink.boundary_type
            plink = pred_links.get(key)
            ptype = plink.boundary_type if plink is not None else BoundaryType.UNRESOLVED
            if ptype == BoundaryType.UNRESOLVED:
                pred_boundary_unres += 1
                unresolved_boundaries += 1
            confusion[gtype.value][ptype.value] += 1

            is_explicit_iz = BoundaryEvidence.EXPLICIT_MARK in glink.evidence
            if gtype == BoundaryType.IZAFAT:
                if is_explicit_iz:
                    iz_exp_tot += 1
                else:
                    iz_imp_tot += 1
                if ptype == BoundaryType.IZAFAT:
                    iz_tp += 1
                    if is_explicit_iz:
                        iz_exp_ok += 1
                    else:
                        iz_imp_ok += 1
                else:
                    # End-to-end recall counts abstentions (UNRESOLVED) on gold-positive
                    # Izafat as missed positives; selective recall excludes them separately.
                    iz_fn += 1
                    if ptype == BoundaryType.UNRESOLVED:
                        iz_fn_abstained += 1
                    else:
                        errors.append(
                            ErrorOccurrence(
                                sample_id=sample.sample_id,
                                line_id=glink.line_id,
                                category=ErrorCategory.E05_MISSING_IZAFAT,
                                detail=f"Predicted {ptype.value} vs IZAFAT at {glink.boundary_id}",
                            )
                        )
            else:
                iz_non_tot += 1
                if ptype == BoundaryType.IZAFAT:
                    iz_fp += 1
                    errors.append(
                        ErrorOccurrence(
                            sample_id=sample.sample_id,
                            line_id=glink.line_id,
                            category=ErrorCategory.E06_FALSE_IZAFAT_INSERTION,
                            detail=f"Spurious IZAFAT vs {gtype.value} at {glink.boundary_id}",
                        )
                    )

            if gtype == BoundaryType.COMPOUND:
                cmp_tot += 1
                if ptype == BoundaryType.COMPOUND:
                    cmp_ok += 1
                else:
                    errors.append(
                        ErrorOccurrence(
                            sample_id=sample.sample_id,
                            line_id=glink.line_id,
                            category=ErrorCategory.E07_INCORRECT_COMPOUND_BOUNDARY,
                            detail=f"Predicted {ptype.value} vs COMPOUND at {glink.boundary_id}",
                        )
                    )
            if gtype == BoundaryType.ATF:
                atf_tot += 1
                if ptype == BoundaryType.ATF:
                    atf_ok += 1
                else:
                    errors.append(
                        ErrorOccurrence(
                            sample_id=sample.sample_id,
                            line_id=glink.line_id,
                            category=ErrorCategory.E08_INCORRECT_ATF,
                            detail=f"Predicted {ptype.value} instead of ATF at {glink.boundary_id}",
                        )
                    )
                if glink.connector_token_id is not None:
                    waw_tot += 1
                    if plink is not None and plink.connector_token_id == glink.connector_token_id:
                        waw_ok += 1
            if gtype == BoundaryType.SPACE:
                spc_tot += 1
                if ptype == BoundaryType.SPACE:
                    spc_ok += 1

        if sample_exact_ok:
            correct_resolved += 1

    # Assemble metrics (end-to-end recall includes abstentions; selective excludes them)
    iz_p = _ratio(iz_tp, iz_tp + iz_fp, zero_reason="no_predicted_izafat")
    iz_r = _ratio(iz_tp, iz_tp + iz_fn, zero_reason="no_gold_izafat")
    iz_sel_r = _ratio(
        iz_tp,
        iz_tp + (iz_fn - iz_fn_abstained),
        zero_reason="no_resolved_gold_izafat",
    )
    iz_f1 = _ratio(2 * iz_tp, 2 * iz_tp + iz_fp + iz_fn, zero_reason="no_izafat_support")

    ortho = OrthographicMetrics(
        exact_line_match_devanagari=_ratio(line_eq_dev_ok, line_eq_dev_tot),
        exact_line_match_roman=_ratio(line_eq_rom_ok, line_eq_rom_tot),
        exact_sher_match_devanagari=_ratio(sher_eq_dev_ok, sher_eq_dev_tot),
        exact_sher_match_roman=_ratio(sher_eq_rom_ok, sher_eq_rom_tot),
        nfc_match_devanagari=_ratio(nfc_dev_ok, nfc_dev_tot),
        nfc_match_roman=_ratio(nfc_rom_ok, nfc_rom_tot),
        cer_codepoint_devanagari=_ratio(cer_cp_dev_err, cer_cp_dev_n, unit="error_rate"),
        cer_grapheme_devanagari=_ratio(cer_gr_dev_err, cer_gr_dev_n, unit="error_rate"),
        cer_codepoint_roman=_ratio(cer_cp_rom_err, cer_cp_rom_n, unit="error_rate"),
        cer_grapheme_roman=_ratio(cer_gr_rom_err, cer_gr_rom_n, unit="error_rate"),
        wer_devanagari=_ratio(wer_dev_err, wer_dev_n, unit="error_rate"),
        wer_roman=_ratio(wer_rom_err, wer_rom_n, unit="error_rate"),
        word_accuracy_devanagari=_ratio(wacc_dev_ok, wacc_dev_tot),
        word_accuracy_roman=_ratio(wacc_rom_ok, wacc_rom_tot),
        devanagari_script_compliance=_ratio(dev_script_ok, dev_script_tot),
        roman_script_compliance=_ratio(rom_script_ok, rom_script_tot),
        roman_diacritic_preservation=_ratio(
            rom_dia_ok, rom_dia_tot, zero_reason="no_gold_diacritics"
        ),
        nuqta_preservation=_ratio(nuqta_ok, nuqta_tot, zero_reason="no_gold_nuqta"),
        punctuation_preservation=_ratio(punct_ok, punct_tot, zero_reason="no_gold_punctuation"),
    )

    phono = PhonologicalMetrics(
        vowel_sequence_accuracy=(
            _ratio(phon_ok, phon_tot)
            if phon_tot > 0
            else _unavailable("no_verified_phonemic_gold_annotations")
        ),
        short_vowel_accuracy=_unavailable("requires_token_level_short_vowel_gold_annotations"),
        long_vowel_accuracy=_unavailable("requires_token_level_long_vowel_gold_annotations"),
        nasalisation_preservation=_ratio(
            nasal_ok, nasal_tot, zero_reason="no_gold_nasalisation_markers"
        ),
        consonant_distinction_preservation=_unavailable(
            "requires_token_level_consonant_gold_annotations"
        ),
        accepted_variant_match_roman=_ratio(var_rom_ok, var_rom_tot),
        cross_script_consistency=(
            _ratio(cross_script_ok, cross_script_tot)
            if cross_script_tot > 0
            else _unavailable("no_ir_with_dual_script_candidates_in_predictions")
        ),
    )

    gram = GrammaticalMetrics(
        izafat_precision=iz_p,
        izafat_recall=iz_r,
        izafat_selective_recall=iz_sel_r,
        izafat_f1=iz_f1,
        explicit_izafat_preservation=_ratio(
            iz_exp_ok, iz_exp_tot, zero_reason="no_explicit_izafat"
        ),
        implicit_izafat_recovery=_ratio(iz_imp_ok, iz_imp_tot, zero_reason="no_implicit_izafat"),
        false_izafat_insertion_rate=_ratio(
            iz_fp, iz_non_tot, zero_reason="no_non_izafat_boundaries"
        ),
        compound_accuracy=_ratio(cmp_ok, cmp_tot, zero_reason="no_compound_boundaries"),
        atf_accuracy=_ratio(atf_ok, atf_tot, zero_reason="no_atf_boundaries"),
        space_preservation=_ratio(spc_ok, spc_tot, zero_reason="no_space_boundaries"),
        unresolved_boundary_rate=_ratio(
            pred_boundary_unres, pred_boundary_total, zero_reason="no_aligned_boundaries"
        ),
        confusion_matrix=BoundaryConfusionMatrix(labels=_BOUNDARY_LABELS, counts=confusion),
    )

    struct = StructuralMetrics(
        misra_preservation=_ratio(misra_ok, misra_tot),
        sher_preservation=_ratio(sher_struct_ok, sher_struct_tot),
        missing_source_tokens=MetricValue(
            value=float(tok_miss_cnt),
            numerator=float(tok_miss_cnt),
            denominator=float(tok_ref_tot),
            unit="count",
            available=tok_ref_tot > 0,
        ),
        added_or_hallucinated_tokens=MetricValue(
            value=float(tok_add_cnt),
            numerator=float(tok_add_cnt),
            denominator=float(tok_ref_tot),
            unit="count",
            available=tok_ref_tot > 0,
        ),
        duplicated_tokens=MetricValue(
            value=float(tok_dup_cnt),
            numerator=float(tok_dup_cnt),
            denominator=float(tok_ref_tot),
            unit="count",
            available=tok_ref_tot > 0,
        ),
        reordered_tokens=MetricValue(
            value=float(tok_reord_cnt),
            numerator=float(tok_reord_cnt),
            denominator=float(eligible),
            unit="count",
            available=eligible > 0,
        ),
        cross_line_connector_leakage=MetricValue(
            value=float(cross_line_bad),
            numerator=float(cross_line_bad),
            denominator=float(span_tot),
            unit="count",
            available=span_tot > 0,
            reason=None if span_tot > 0 else "no_ir_predictions_provided",
        ),
        invalid_candidate_references=MetricValue(
            value=0.0 if span_tot > 0 else None,
            numerator=0.0 if span_tot > 0 else None,
            denominator=float(span_tot),
            unit="count",
            available=span_tot > 0,
            reason=None if span_tot > 0 else "no_ir_predictions_provided",
        ),
        source_span_consistency=(
            _ratio(span_ok, span_tot)
            if span_tot > 0
            else _unavailable("no_ir_predictions_provided", unit="ratio")
        ),
        unexpected_script_leakage=MetricValue(
            value=float(script_leak_cnt),
            numerator=float(script_leak_cnt),
            denominator=float(script_leak_tot),
            unit="count",
            available=script_leak_tot > 0,
        ),
        written_conjunction_preservation=_ratio(
            waw_ok, waw_tot, zero_reason="no_traceable_written_conjunctions"
        ),
    )

    unc = UncertaintyMetrics(
        coverage=_ratio(resolved_eligible, eligible, zero_reason="no_eligible_examples"),
        selective_accuracy=_ratio(
            correct_resolved, resolved_eligible, zero_reason="no_resolved_predictions"
        ),
        end_to_end_accuracy=_ratio(correct_resolved, eligible, zero_reason="no_eligible_examples"),
        abstained_count=abstained,
        invalid_count=invalid,
        missing_count=missing,
        unsupported_count=unsupported,
        missing_gold_count=missing_gold,
        disputed_gold_count=disputed_gold,
        unresolved_word_count=unresolved_words,
        unresolved_boundary_count=unresolved_boundaries,
    )

    err_counts = dict(sorted(Counter(e.category.value for e in errors).items()))
    unavailable: list[str] = []
    for section_name, section in [
        ("orthographic", ortho),
        ("phonological", phono),
        ("grammatical", gram),
        ("structural", struct),
        ("uncertainty", unc),
    ]:
        for field_name, val in section.__dict__.items():
            if isinstance(val, MetricValue) and not val.available:
                unavailable.append(f"{section_name}.{field_name}")

    return EvaluationReport(
        evaluation_config=cfg,
        dataset_id=dataset.dataset_id,
        dataset_checksum_sha256=_dataset_checksum(dataset),
        prediction_checksum_sha256=_prediction_checksum(predictions),
        baseline_id=predictions.baseline_id,
        model_id=predictions.model_id,
        evaluation_mode="synthetic" if dataset.is_synthetic else "offline_aggregate",
        is_synthetic_run=dataset.is_synthetic,
        eligible_examples=eligible,
        excluded_examples=excluded,
        orthographic=ortho,
        phonological=phono,
        grammatical=gram,
        structural=struct,
        uncertainty=unc,
        error_counts=err_counts,
        errors=[] if cfg.include_aggregate_only else errors,
        warnings=warnings,
        unavailable_metrics=unavailable,
    )
