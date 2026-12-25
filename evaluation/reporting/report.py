"""Deterministic JSON and Markdown report formatting (no volatile timestamps)."""

from __future__ import annotations

import json
from pathlib import Path

from evaluation.schemas.evaluation import EvaluationReport, MetricValue


def _fmt(metric: MetricValue) -> str:
    if not metric.available or metric.value is None:
        return f"N/A ({metric.reason or 'unavailable'})"
    if metric.unit == "count":
        return f"{int(metric.value)} (den={int(metric.denominator or 0)})"
    return f"{metric.value:.4f} ({int(metric.numerator or 0)}/{int(metric.denominator or 0)})"


def render_report_json(report: EvaluationReport) -> str:
    """Serialize report deterministically without volatile timestamps."""
    return (
        json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2, sort_keys=True)
        + "\n"
    )


def render_report_markdown(report: EvaluationReport) -> str:
    """Render concise aggregate Markdown summary safe for offline inspection."""
    synth_note = (
        "> **Synthetic run**: these numbers verify evaluation infrastructure only "
        "and do NOT represent real-world Harf transliteration accuracy.\n\n"
        if report.is_synthetic_run
        else ""
    )
    o = report.orthographic
    p = report.phonological
    g = report.grammatical
    s = report.structural
    lines = [
        f"# HarfBench Evaluation Report — `{report.baseline_id}`",
        "",
        synth_note.rstrip("\n"),
        "",
        f"- **Dataset**: `{report.dataset_id}` (`{report.evaluation_mode}`)",
        f"- **Dataset SHA-256**: `{report.dataset_checksum_sha256[:16]}...`",
        f"- **Prediction SHA-256**: `{report.prediction_checksum_sha256[:16]}...`",
        f"- **Eligible / Excluded**: `{report.eligible_examples}` / `{report.excluded_examples}`",
        f"- **Coverage**: {_fmt(report.uncertainty.coverage)}",
        f"- **Selective accuracy**: {_fmt(report.uncertainty.selective_accuracy)}",
        f"- **End-to-end accuracy**: {_fmt(report.uncertainty.end_to_end_accuracy)}",
        "",
        "## Layer A — Orthographic",
        (
            f"- Exact sher match (Deva / Roman): "
            f"{_fmt(o.exact_sher_match_devanagari)} / {_fmt(o.exact_sher_match_roman)}"
        ),
        (
            f"- CER code-point (Deva / Roman): "
            f"{_fmt(o.cer_codepoint_devanagari)} / {_fmt(o.cer_codepoint_roman)}"
        ),
        (
            f"- CER grapheme (Deva / Roman): "
            f"{_fmt(o.cer_grapheme_devanagari)} / {_fmt(o.cer_grapheme_roman)}"
        ),
        f"- WER (Deva / Roman): {_fmt(o.wer_devanagari)} / {_fmt(o.wer_roman)}",
        f"- Nuqta preservation: {_fmt(o.nuqta_preservation)}",
        f"- Roman diacritics: {_fmt(o.roman_diacritic_preservation)}",
        "",
        "## Layer B — Phonological",
        f"- Vowel sequence accuracy: {_fmt(p.vowel_sequence_accuracy)}",
        f"- Accepted variant match (Roman): {_fmt(p.accepted_variant_match_roman)}",
        f"- Nasalisation preservation: {_fmt(p.nasalisation_preservation)}",
        f"- Cross-script consistency: {_fmt(p.cross_script_consistency)}",
        "",
        "## Layer C — Grammatical Boundaries",
        (
            f"- Izāfat Precision / Recall / F1: {_fmt(g.izafat_precision)} / "
            f"{_fmt(g.izafat_recall)} / {_fmt(g.izafat_f1)}"
        ),
        f"- Explicit Izāfat preservation: {_fmt(g.explicit_izafat_preservation)}",
        f"- Implicit Izāfat recovery: {_fmt(g.implicit_izafat_recovery)}",
        f"- False Izāfat insertion rate: {_fmt(g.false_izafat_insertion_rate)}",
        f"- Compound accuracy: {_fmt(g.compound_accuracy)}",
        f"- Atf accuracy: {_fmt(g.atf_accuracy)}",
        f"- Space preservation: {_fmt(g.space_preservation)}",
        "",
        "## Layer D — Structural Integrity",
        (
            f"- Misra / Sher preservation: "
            f"{_fmt(s.misra_preservation)} / {_fmt(s.sher_preservation)}"
        ),
        f"- Script leakage count: {_fmt(s.unexpected_script_leakage)}",
        (
            f"- Missing / Added tokens: "
            f"{_fmt(s.missing_source_tokens)} / {_fmt(s.added_or_hallucinated_tokens)}"
        ),
        f"- Written conjunction preservation: {_fmt(s.written_conjunction_preservation)}",
        "",
        "## Error Counts",
    ]
    if report.error_counts:
        for code, count in sorted(report.error_counts.items()):
            lines.append(f"- `{code}`: {count}")
    else:
        lines.append("- None")
    if report.unavailable_metrics:
        lines.extend(["", f"## Unavailable Metrics ({len(report.unavailable_metrics)})"])
        for name in report.unavailable_metrics:
            lines.append(f"- `{name}`")
    return "\n".join(lines).strip() + "\n"


def write_report(
    report: EvaluationReport,
    *,
    json_path: Path | None = None,
    markdown_path: Path | None = None,
) -> None:
    """Persist report artefacts to explicit output paths."""
    if json_path is not None:
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(render_report_json(report), encoding="utf-8")
    if markdown_path is not None:
        markdown_path.parent.mkdir(parents=True, exist_ok=True)
        markdown_path.write_text(render_report_markdown(report), encoding="utf-8")
