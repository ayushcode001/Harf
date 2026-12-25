"""Offline command-line interface for HarfBench validation, review, and evaluation.

Usage examples (PowerShell):
    .venv\\Scripts\\python.exe -m evaluation.cli validate --input lines.jsonl
    .venv\\Scripts\\python.exe -m evaluation.cli export-review --dataset raw.json --output r.tsv
    .venv\\Scripts\\python.exe -m evaluation.cli evaluate --dataset ds.json --predictions p.json
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from evaluation.adapters.private_reference import (
    load_dataset_json,
    load_private_reference_dataset,
    save_dataset_json,
)
from evaluation.adapters.review_workflow import export_review_tsv, import_review_tsv
from evaluation.adapters.splits import audit_dataset_splits
from evaluation.metrics.core import evaluate_predictions
from evaluation.reporting.report import render_report_json, render_report_markdown, write_report
from evaluation.schemas.evaluation import EvaluationConfig, PredictionSet


def _load_any_dataset(path: Path):
    if path.suffix.lower() == ".jsonl":
        return load_private_reference_dataset(path)
    return load_dataset_json(path)


def cmd_validate(args: argparse.Namespace) -> int:
    dataset = _load_any_dataset(Path(args.input))
    if args.save_json:
        save_dataset_json(dataset, Path(args.save_json))
    status_counts = dict(
        sorted(Counter(s.annotation_status.value for s in dataset.samples).items())
    )
    split_counts = dict(sorted(Counter(s.split.value for s in dataset.samples).items()))
    flagged = sum(1 for s in dataset.samples if s.linguistic_phenomena)
    summary = {
        "status": "ok",
        "dataset_id": dataset.dataset_id,
        "source_checksum_sha256": dataset.source_checksum_sha256,
        "samples_couplets": len(dataset.samples),
        "total_misras": sum(len(s.misras) for s in dataset.samples),
        "human_approved": sum(1 for s in dataset.samples if s.is_human_approved),
        "review_status_counts": status_counts,
        "split_counts": split_counts,
        "samples_with_flags": flagged,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_export_review(args: argparse.Namespace) -> int:
    dataset = _load_any_dataset(Path(args.dataset))
    rows = export_review_tsv(dataset, Path(args.output))
    print(json.dumps({"status": "ok", "exported_rows": rows, "output": args.output}, indent=2))
    return 0


def cmd_import_review(args: argparse.Namespace) -> int:
    dataset = _load_any_dataset(Path(args.dataset))
    updated, summary = import_review_tsv(
        dataset,
        Path(args.review_tsv),
        reviewer_id=args.reviewer,
    )
    save_dataset_json(updated, Path(args.output))
    print(json.dumps({"status": "ok", "output": args.output, **summary}, indent=2))
    return 0


def cmd_audit_splits(args: argparse.Namespace) -> int:
    dataset = _load_any_dataset(Path(args.dataset))
    dev_texts: list[str] = []
    if args.dev_fixture:
        fixture = json.loads(Path(args.dev_fixture).read_text(encoding="utf-8"))
        dev_texts.append(str(fixture["input_urdu"]))
    audit = audit_dataset_splits(dataset, dev_fixture_texts=dev_texts)
    payload = {
        "status": "leakage_detected" if audit.has_leakage else "ok",
        "split_counts": audit.split_counts,
        "exact_duplicate_groups": audit.exact_duplicate_groups,
        "normalised_duplicate_groups": audit.normalised_duplicate_groups,
        "near_duplicate_pairs": audit.near_duplicate_pairs,
        "poem_group_split_leaks": audit.poem_group_split_leaks,
        "dev_fixture_overlaps": audit.dev_fixture_overlaps,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 1 if audit.has_leakage else 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    dataset = _load_any_dataset(Path(args.dataset))
    preds = PredictionSet.model_validate_json(Path(args.predictions).read_text(encoding="utf-8"))
    cfg = EvaluationConfig(
        allow_approved_double_vowel_equivalence=args.allow_double_vowel_equiv,
        allow_approved_retroflex_case_equivalence=args.allow_retroflex_case_equiv,
        allow_kh_gh_nuqta_equivalence=args.allow_kh_gh_equiv,
        require_human_approved=args.require_approved,
        include_aggregate_only=not args.include_errors,
    )
    report = evaluate_predictions(dataset, preds, config=cfg)
    write_report(
        report,
        json_path=Path(args.json_out) if args.json_out else None,
        markdown_path=Path(args.md_out) if args.md_out else None,
    )
    if args.format == "markdown":
        print(render_report_markdown(report))
    else:
        print(render_report_json(report))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="harf-eval", description="HarfBench offline evaluation CLI"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Validate dataset JSON or private lines.jsonl")
    p_val.add_argument("--input", required=True)
    p_val.add_argument("--save-json")
    p_val.set_defaults(func=cmd_validate)

    p_exp = sub.add_parser("export-review", help="Export UTF-8-BOM reviewer TSV")
    p_exp.add_argument("--dataset", required=True)
    p_exp.add_argument("--output", required=True)
    p_exp.set_defaults(func=cmd_export_review)

    p_imp = sub.add_parser("import-review", help="Validate and import completed reviewer TSV")
    p_imp.add_argument("--dataset", required=True)
    p_imp.add_argument("--review-tsv", required=True)
    p_imp.add_argument("--output", required=True)
    p_imp.add_argument("--reviewer", default="human_reviewer")
    p_imp.set_defaults(func=cmd_import_review)

    p_aud = sub.add_parser("audit-splits", help="Audit duplicates and poem-level leakage")
    p_aud.add_argument("--dataset", required=True)
    p_aud.add_argument("--dev-fixture")
    p_aud.set_defaults(func=cmd_audit_splits)

    p_ev = sub.add_parser("evaluate", help="Run deterministic offline evaluation")
    p_ev.add_argument("--dataset", required=True)
    p_ev.add_argument("--predictions", required=True)
    p_ev.add_argument("--json-out")
    p_ev.add_argument("--md-out")
    p_ev.add_argument("--format", choices=["json", "markdown"], default="markdown")
    p_ev.add_argument("--allow-double-vowel-equiv", action="store_true")
    p_ev.add_argument("--allow-retroflex-case-equiv", action="store_true")
    p_ev.add_argument("--allow-kh-gh-equiv", action="store_true")
    p_ev.add_argument("--require-approved", action="store_true")
    p_ev.add_argument("--include-errors", action="store_true")
    p_ev.set_defaults(func=cmd_evaluate)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
