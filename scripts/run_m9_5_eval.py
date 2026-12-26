"""Reproducible M9.5 controlled evaluation runner (R0 -> R1 -> R2 -> R3).

Strictly processes ONLY owner-authorised dev scans (scan_01, scan_02, scan_03).
scan_04.png is never touched. Reference answers, editorial notes, and Harf_M9_Review.xlsx
are NEVER transmitted externally — only source Urdu couplets are passed to the engine.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from app.config import get_settings  # noqa: E402
from app.engine.hybrid_pipeline import PipelineMode, run_hybrid_pipeline  # noqa: E402
from app.linguistics.lexical_store import LexicalStore  # noqa: E402
from app.linguistics.roman_normalizer import canonicalize_roman_line  # noqa: E402
from app.ocr.layout import reconstruct_poetry_layout  # noqa: E402
from app.ocr.ocr_review import (  # noqa: E402
    check_radif_consistency,
    flag_dot_confusion_candidates,
    suggest_word_boundary_fixes,
)
from app.ocr.schemas import OcrDocument  # noqa: E402
from app.providers.sarvam import SarvamClient  # noqa: E402
from evaluate_m9_5 import evaluate_predictions, write_html_diff  # noqa: E402

GOLD_PATH = PROJECT_ROOT / "data" / "private" / "m9_page_review" / "gold_v1.jsonl"
M9_OCR_DIR = PROJECT_ROOT / "local_cache" / "m9_ocr"
OUT_DIR = PROJECT_ROOT / "local_cache" / "m9_5"
REVIEW_DIR = PROJECT_ROOT / "data" / "private" / "m9_page_review"
MAX_M9_5_BUDGET_INR = 20.0


def _load_gold() -> list[dict[str, object]]:
    return [
        json.loads(ln) for ln in GOLD_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()
    ]


def _load_store() -> LexicalStore:
    settings = get_settings()
    db_path = PROJECT_ROOT / settings.lexicon_db_path
    return LexicalStore(db_path)


def run_ocr_audit() -> None:
    store = _load_store()
    report: dict[str, object] = {}
    for scan in ("scan_01", "scan_02", "scan_03"):
        doc = OcrDocument.model_validate_json(
            (M9_OCR_DIR / f"{scan}_sarvam_doc_ai_P0.json").read_text(encoding="utf-8")
        )
        pg = doc.pages[0]
        lay = reconstruct_poetry_layout(pg.blocks, page_height=pg.image_height)
        poetic_lines = [ln.text for ln in lay.lines if ln.role == "poetry_line"]
        b_sugg = suggest_word_boundary_fixes(poetic_lines, store)
        dot_flags = flag_dot_confusion_candidates(poetic_lines, store)
        radif = check_radif_consistency(poetic_lines)
        report[scan] = {
            "poetic_lines": len(poetic_lines),
            "excluded_roles": [ln.role for ln in lay.excluded_lines],
            "couplet_groups": len(lay.couplet_groups),
            "boundary_suggestions_count": len(b_sugg),
            "boundary_suggestion_locations": [
                {"line_idx": s.line_index, "shift": s.shift, "evidence": s.evidence} for s in b_sugg
            ],
            "dot_confusion_flags_count": len(dot_flags),
            "radif_detected": radif.detected_radif is not None,
            "radif_coverage": f"{len(radif.matching_line_indices)}/{radif.total_poetic_lines}",
            "radif_inconsistent_lines": [idx for idx, _ in radif.inconsistent_endings],
        }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "ocr_audit_aggregate.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


def run_r1_roman_only() -> None:
    gold = _load_gold()
    pred_map = {
        str(r["sample_id"]): {
            "devanagari": str(r["m9_devanagari"]),
            "roman": canonicalize_roman_line(str(r["m9_roman"])),
            "execution_status": str(r["m9_execution_status"]),
            "chunk_index": str(r["m9_chunk_index"]),
            "warnings": r.get("m9_chunk_warnings", []),
        }
        for r in gold
    }
    res = evaluate_predictions(gold, pred_map, label="R1_roman_canon_only", run_oracle=False)
    print(json.dumps(res["transliteration_32_lines"], indent=2))


def run_engine_over_couplets(*, mode: PipelineMode, label: str, use_raw_ocr: bool) -> None:
    settings = get_settings()
    store = _load_store()
    gold = _load_gold()
    poetic = [r for r in gold if not r["is_dedication"]]

    # Group strictly by couplet_id (2 poetic lines per call; zero reference answers passed!).
    couplets: dict[str, list[dict[str, object]]] = {}
    for r in poetic:
        couplets.setdefault(str(r["couplet_id"]), []).append(r)

    provider = SarvamClient(settings) if mode is PipelineMode.HYBRID else None
    pred_map: dict[str, dict[str, object]] = {}
    total_cost = 0.0
    total_latency = 0.0
    degraded = 0
    failed = 0
    degraded_log: list[dict[str, object]] = []

    for idx, cid in enumerate(sorted(couplets)):
        rows = couplets[cid]
        if idx > 0 and mode is PipelineMode.HYBRID:
            time.sleep(0.85)
        if mode is PipelineMode.HYBRID and total_cost >= MAX_M9_5_BUDGET_INR - 0.5:
            raise RuntimeError(f"Approaching M9.5 ₹{MAX_M9_5_BUDGET_INR:.2f} cap; stopping.")

        # Use ONLY source Urdu lines (raw OCR for E2E or approved Urdu for translit-only).
        src_field = "raw_ocr_urdu" if use_raw_ocr else "approved_urdu"
        urdu_block = "\n".join(str(r[src_field]) for r in rows)

        t0 = time.perf_counter()
        res = run_hybrid_pipeline(
            urdu_block,
            mode=mode,
            store=store,
            provider=provider,
            model_id=settings.hybrid_default_model,
            enable_fallback_fix=True,
            include_lexical_meta=True,
            include_grammar_constraints=True,
            enable_mwe_evidence=True,
            enable_morph_hints=True,
            enable_persian_plural=True,
            enable_joint_phrase=settings.enable_contrastive_boundary,
            enable_contrastive_boundary=settings.enable_contrastive_boundary,
            contrastive_model_id=settings.hybrid_default_model,
            max_contrastive_calls=settings.max_contrastive_calls,
            include_diagnostics=False,
            experiment_id=f"m9_5_{label}",
        )
        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        total_latency += elapsed
        cost = float(res.metadata.get("estimated_cost_inr") or 0.0)
        total_cost += cost
        exec_status = str(res.metadata.get("execution_status") or res.status)
        reasons = list(res.metadata.get("degraded_reasons") or [])
        if exec_status == "hybrid_degraded":
            degraded += 1
            degraded_log.append(
                {
                    "couplet_id": cid,
                    "status": exec_status,
                    "reasons": reasons,
                    "warnings": res.warnings,
                }
            )
        elif exec_status == "hybrid_failed":
            failed += 1
            degraded_log.append(
                {
                    "couplet_id": cid,
                    "status": exec_status,
                    "reasons": reasons,
                    "warnings": res.warnings,
                }
            )

        d_lines = res.devanagari.splitlines()
        r_lines = res.roman.splitlines()
        for i, row in enumerate(rows):
            pred_map[str(row["sample_id"])] = {
                "devanagari": d_lines[i] if i < len(d_lines) else "",
                "roman": r_lines[i] if i < len(r_lines) else "",
                "execution_status": exec_status,
                "chunk_index": str(idx),
                "warnings": res.warnings,
            }

    summary = evaluate_predictions(gold, pred_map, label=label, run_oracle=False)
    summary["run_meta"] = {
        "mode": mode.value,
        "input_source": "raw_ocr_urdu" if use_raw_ocr else "approved_urdu",
        "couplets_run": len(couplets),
        "degraded_couplets": degraded,
        "failed_couplets": failed,
        "degraded_log": degraded_log,
        "total_latency_ms": round(total_latency, 2),
        "avg_latency_ms": round(total_latency / max(1, len(couplets)), 2),
        "total_estimated_cost_inr": round(total_cost, 6),
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{label}_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=["ocr-audit", "r1-offline", "r2-offline", "r3-live", "r3-live-raw", "diff-html"],
    )
    parser.add_argument("--label", default="")
    args = parser.parse_args()

    if args.action == "ocr-audit":
        run_ocr_audit()
    elif args.action == "r1-offline":
        run_r1_roman_only()
    elif args.action == "r2-offline":
        run_engine_over_couplets(
            mode=PipelineMode.OFFLINE,
            label=args.label or "R2_offline_approved_urdu",
            use_raw_ocr=False,
        )
    elif args.action == "r3-live":
        run_engine_over_couplets(
            mode=PipelineMode.HYBRID,
            label=args.label or "R3_live_approved_urdu",
            use_raw_ocr=False,
        )
    elif args.action == "r3-live-raw":
        run_engine_over_couplets(
            mode=PipelineMode.HYBRID,
            label=args.label or "R3_live_raw_ocr_e2e",
            use_raw_ocr=True,
        )
    elif args.action == "diff-html":
        write_html_diff(
            OUT_DIR / "R0_m9_baseline_eval_private.json",
            OUT_DIR / "R3_live_approved_urdu_eval_private.json",
            REVIEW_DIR / "m9_5_before_after_report.html",
        )
        print(
            json.dumps(
                {"status": "ok", "report": str(REVIEW_DIR / "m9_5_before_after_report.html")}
            )
        )


if __name__ == "__main__":
    main()
