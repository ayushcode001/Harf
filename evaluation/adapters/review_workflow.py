"""Spreadsheet-safe human review TSV export and validated import workflow."""

from __future__ import annotations

import csv
from pathlib import Path

from evaluation.schemas.dataset import HarfBenchDataset, HarfBenchReviewStatus

REVIEW_COLUMNS = [
    "sample_id",
    "sher_id",
    "line_id",
    "split",
    "urdu_input",
    "supplied_devanagari",
    "supplied_roman",
    "proposed_canonical_devanagari",
    "proposed_canonical_roman",
    "review_flags",
    "accepted_variants",
    "corrected_devanagari",
    "corrected_roman",
    "reviewer_decision",
    "reviewer_notes",
    "exclusion_reason",
]

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_VALID_DECISIONS = {s.value for s in HarfBenchReviewStatus}


def neutralise_spreadsheet_cell(value: str) -> str:
    """Guard against spreadsheet formula execution without altering raw JSON stores."""
    if value and value[0] in _FORMULA_PREFIXES:
        return "'" + value
    return value


def restore_spreadsheet_cell(value: str) -> str:
    """Strip a single leading formula-escape apostrophe added by export."""
    if len(value) >= 2 and value[0] == "'" and value[1] in _FORMULA_PREFIXES:
        return value[1:]
    return value


def export_review_tsv(dataset: HarfBenchDataset, output_path: Path) -> int:
    """Export one UTF-8-BOM TSV row per misra for Excel / LibreOffice review.

    Returns the number of exported rows.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    row_count = 0
    with output_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REVIEW_COLUMNS, delimiter="\t")
        writer.writeheader()
        for sample in dataset.samples:
            for misra in sample.misras:
                row = {
                    "sample_id": sample.sample_id,
                    "sher_id": sample.sher_id,
                    "line_id": misra.line_id,
                    "split": sample.split.value,
                    "urdu_input": misra.raw_urdu,
                    "supplied_devanagari": misra.supplied_devanagari or "",
                    "supplied_roman": misra.supplied_roman or "",
                    "proposed_canonical_devanagari": misra.canonical_devanagari or "",
                    "proposed_canonical_roman": misra.canonical_roman or "",
                    "review_flags": ",".join(misra.review_flags),
                    "accepted_variants": " | ".join(misra.accepted_roman_variants),
                    "corrected_devanagari": "",
                    "corrected_roman": "",
                    "reviewer_decision": sample.annotation_status.value,
                    "reviewer_notes": sample.reviewer_notes or "",
                    "exclusion_reason": sample.exclusion_reason or "",
                }
                safe_row = {k: neutralise_spreadsheet_cell(v) for k, v in row.items()}
                writer.writerow(safe_row)
                row_count += 1
    return row_count


def import_review_tsv(
    dataset: HarfBenchDataset,
    review_tsv_path: Path,
    *,
    reviewer_id: str = "human_reviewer",
) -> tuple[HarfBenchDataset, dict[str, int]]:
    """Validate and apply explicit human decisions into a copy of `dataset`.

    Never auto-approves blank or unreviewed entries.
    """
    sample_map = {s.sample_id: s.model_copy(deep=True) for s in dataset.samples}
    seen_lines: set[str] = set()
    updated_samples: set[str] = set()
    unresolved_count = 0

    with review_tsv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if reader.fieldnames is None:
            raise ValueError("Review TSV is missing a header row.")
        missing_cols = [c for c in REVIEW_COLUMNS if c not in reader.fieldnames]
        if missing_cols:
            raise ValueError(f"Review TSV missing required columns: {missing_cols}")

        for row_num, raw_row in enumerate(reader, start=2):
            row = {k: restore_spreadsheet_cell((v or "").strip()) for k, v in raw_row.items()}
            sample_id = row["sample_id"]
            line_id = row["line_id"]
            if sample_id not in sample_map:
                raise ValueError(f"Row {row_num}: unknown sample_id '{sample_id}'.")
            if line_id in seen_lines:
                raise ValueError(f"Row {row_num}: duplicate line_id '{line_id}'.")
            seen_lines.add(line_id)

            decision_raw = (
                row["reviewer_decision"].upper() or HarfBenchReviewStatus.UNREVIEWED.value
            )
            if decision_raw not in _VALID_DECISIONS:
                raise ValueError(f"Row {row_num}: invalid reviewer_decision '{decision_raw}'.")
            decision = HarfBenchReviewStatus(decision_raw)

            sample = sample_map[sample_id]
            misra = next((m for m in sample.misras if m.line_id == line_id), None)
            if misra is None:
                raise ValueError(f"Row {row_num}: line_id '{line_id}' not in '{sample_id}'.")

            # Apply explicit corrections only if provided by the human reviewer.
            if row["corrected_devanagari"]:
                misra.canonical_devanagari = row["corrected_devanagari"]
            if row["corrected_roman"]:
                misra.canonical_roman = row["corrected_roman"]
            if row["accepted_variants"]:
                misra.accepted_roman_variants = [
                    v.strip() for v in row["accepted_variants"].split("|") if v.strip()
                ]
            if row["reviewer_notes"]:
                sample.reviewer_notes = row["reviewer_notes"]
            if row["exclusion_reason"]:
                sample.exclusion_reason = row["exclusion_reason"]

            if decision == HarfBenchReviewStatus.EXCLUDED and not sample.exclusion_reason:
                raise ValueError(f"Row {row_num}: EXCLUDED sample requires exclusion_reason.")

            if decision in {
                HarfBenchReviewStatus.ACCEPTED,
                HarfBenchReviewStatus.ACCEPTED_WITH_VARIANTS,
            }:
                if misra.canonical_devanagari is None:
                    misra.canonical_devanagari = misra.supplied_devanagari
                if misra.canonical_roman is None:
                    misra.canonical_roman = misra.supplied_roman
                sample.review_provenance = f"human_reviewed:{reviewer_id}"
                updated_samples.add(sample_id)
            else:
                unresolved_count += 1

            sample.annotation_status = decision

    # Recompute couplet-level canonical text only when every misra has values.
    for sample in sample_map.values():
        if all(m.canonical_devanagari is not None for m in sample.misras):
            sample.canonical_devanagari = "\n".join(
                m.canonical_devanagari or "" for m in sample.misras
            )
        if all(m.canonical_roman is not None for m in sample.misras):
            sample.canonical_roman = "\n".join(m.canonical_roman or "" for m in sample.misras)

    updated = dataset.model_copy(update={"samples": list(sample_map.values())})
    summary = {
        "rows_processed": len(seen_lines),
        "samples_approved": sum(1 for s in updated.samples if s.is_human_approved),
        "samples_unresolved_rows": unresolved_count,
        "samples_updated": len(updated_samples),
    }
    return updated, summary
