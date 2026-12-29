"""Offline-safe controlled experiment runner & budget estimator for Model-First A0–A7.

Default mode is strictly `--dry-run` (ZERO network calls, ₹0.00 spend).
Live inference requires explicit `--live --confirm-budget-inr <cap>` AND server-side
`ALLOW_LIVE_INFERENCE=true` + `SARVAM_API_KEY`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

_BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.providers.sarvam import MODEL_PRICING_INR_PER_1M, estimate_cost_inr  # noqa: E402
from app.schemas.model_first import ArchitectureId, ModelFirstResult  # noqa: E402

DEFAULT_SUITE_PATH = Path("evaluation/experiments/model_first_regression_suite.json")

# Conservative per-case token estimates (input, output) per architecture.
EST_TOKENS_PER_CASE: dict[str, tuple[int, int]] = {
    "A0": (2800, 120),  # compact + contrastive joint phrase windows (measured M8/M9.6 ballpark)
    "A1": (160, 140),
    "A2": (360, 150),
    "A3": (480, 160),
    "A4": (520, 260),
    "A5": (620, 420),
    "A6": (1320, 620),  # A5 + verification/repair pass
    "A7": (860, 430),  # A5 + 3 permission-cleared contrastive examples
}


def load_regression_suite(path: Path = DEFAULT_SUITE_PATH) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data.get("cases") or [])


def estimate_suite_cost_inr(
    cases: list[dict[str, Any]],
    architectures: list[ArchitectureId],
    models: list[str],
    *,
    repeat_runs: int = 1,
) -> dict[str, Any]:
    """Compute exact estimated INR cost (ex-GST) using verified repository rates."""
    n = len(cases)
    breakdown: list[dict[str, Any]] = []
    total_inr = 0.0
    unpriced_models: list[str] = []

    for model_id in models:
        if model_id not in MODEL_PRICING_INR_PER_1M:
            unpriced_models.append(model_id)
        for arch in architectures:
            in_tok, out_tok = EST_TOKENS_PER_CASE[arch.value]
            tot_in = in_tok * n * repeat_runs
            tot_out = out_tok * n * repeat_runs
            cost = estimate_cost_inr(model_id, tot_in, tot_out)
            if cost is not None:
                total_inr += cost
            breakdown.append(
                {
                    "model_id": model_id,
                    "architecture": arch.value,
                    "cases": n,
                    "repeats": repeat_runs,
                    "est_input_tokens": tot_in,
                    "est_output_tokens": tot_out,
                    "est_cost_inr": round(cost, 6) if cost is not None else None,
                }
            )
    return {
        "total_cases": n,
        "repeat_runs": repeat_runs,
        "total_est_cost_inr": round(total_inr, 6),
        "unpriced_models": unpriced_models,
        "breakdown": breakdown,
    }


def score_model_first_result(case: dict[str, Any], res: ModelFirstResult) -> dict[str, Any]:
    """Score one experimental result with raw numerators and denominators."""
    exp_d = str(case.get("expected_deva") or "").strip()
    exp_r = str(case.get("expected_roman") or "").strip()
    got_d = res.devanagari.strip()
    got_r = res.roman.strip()

    exp_d_words = exp_d.split()
    got_d_words = got_d.split()
    exp_r_words = exp_r.split()
    got_r_words = got_r.split()

    exact_d_words = sum(1 for a, b in zip(exp_d_words, got_d_words, strict=False) if a == b)
    exact_r_words = sum(1 for a, b in zip(exp_r_words, got_r_words, strict=False) if a == b)

    exp_d_lines = exp_d.split("\n")
    got_d_lines = got_d.split("\n")
    exp_r_lines = exp_r.split("\n")
    got_r_lines = got_r.split("\n")

    exact_lines_d = sum(1 for a, b in zip(exp_d_lines, got_d_lines, strict=False) if a == b)
    exact_lines_r = sum(1 for a, b in zip(exp_r_lines, got_r_lines, strict=False) if a == b)

    # Check Izafat / Atf connector counts (strictly separated from spelling).
    exp_iz_d = exp_d.count("-ए-")
    got_iz_d = got_d.count("-ए-")
    exp_iz_r = exp_r.count("-e-")
    got_iz_r = got_r.count("-e-")
    exp_atf_d = exp_d.count("-ओ-")
    got_atf_d = got_d.count("-ओ-")

    forbidden_hits = [
        pat for pat in (case.get("forbidden_patterns") or []) if pat in got_d or pat in got_r
    ]
    key_toks = case.get("key_tokens") or []
    key_hits = sum(
        1 for kt in key_toks if kt.get("deva", "") in got_d and kt.get("roman", "") in got_r
    )

    cross_disagree = (got_iz_d != got_iz_r) or (got_atf_d != got_r.count("-o-"))
    return {
        "case_id": case["id"],
        "category": case["category"],
        "status": res.status,
        "exact_sher_deva": got_d == exp_d,
        "exact_sher_roman": got_r == exp_r,
        "exact_sher_both": got_d == exp_d and got_r == exp_r,
        "exact_words_deva": [exact_d_words, len(exp_d_words)],
        "exact_words_roman": [exact_r_words, len(exp_r_words)],
        "exact_lines_deva": [exact_lines_d, len(exp_d_lines)],
        "exact_lines_roman": [exact_lines_r, len(exp_r_lines)],
        "izafat_deva": [got_iz_d, exp_iz_d],
        "izafat_roman": [got_iz_r, exp_iz_r],
        "atf_deva": [got_atf_d, exp_atf_d],
        "homograph_key_hits": [key_hits, len(key_toks)],
        "forbidden_pattern_hits": forbidden_hits,
        "cross_script_disagreement": cross_disagree,
        "validation_errors": sum(1 for i in res.validation_issues if i.severity == "error"),
        "unresolved_spans": len(res.unresolved_spans),
        "api_calls": res.api_calls,
        "latency_ms": res.latency_ms,
        "est_cost_inr": res.estimated_cost_inr,
    }


def aggregate_scores(scored: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute honest raw numerator/denominator aggregates across a suite."""
    n = len(scored)
    ed_w = sum(s["exact_words_deva"][0] for s in scored)
    td_w = sum(s["exact_words_deva"][1] for s in scored)
    er_w = sum(s["exact_words_roman"][0] for s in scored)
    tr_w = sum(s["exact_words_roman"][1] for s in scored)
    ed_l = sum(s["exact_lines_deva"][0] for s in scored)
    td_l = sum(s["exact_lines_deva"][1] for s in scored)
    er_l = sum(s["exact_lines_roman"][0] for s in scored)
    tr_l = sum(s["exact_lines_roman"][1] for s in scored)
    kh_ok = sum(s["homograph_key_hits"][0] for s in scored)
    kh_tot = sum(s["homograph_key_hits"][1] for s in scored)
    tot_cost = sum(float(s["est_cost_inr"] or 0.0) for s in scored)
    tot_lat = sum(float(s["latency_ms"] or 0.0) for s in scored)
    return {
        "cases": n,
        "exact_sher_deva": [sum(1 for s in scored if s["exact_sher_deva"]), n],
        "exact_sher_roman": [sum(1 for s in scored if s["exact_sher_roman"]), n],
        "exact_sher_both": [sum(1 for s in scored if s["exact_sher_both"]), n],
        "exact_lines_deva": [ed_l, td_l],
        "exact_lines_roman": [er_l, tr_l],
        "exact_words_deva": [ed_w, td_w],
        "exact_words_roman": [er_w, tr_w],
        "homograph_key_hits": [kh_ok, kh_tot],
        "forbidden_hits_cases": sum(1 for s in scored if s["forbidden_pattern_hits"]),
        "cross_script_disagree": sum(1 for s in scored if s["cross_script_disagreement"]),
        "validation_error_cases": sum(1 for s in scored if s["validation_errors"] > 0),
        "unresolved_spans": sum(s["unresolved_spans"] for s in scored),
        "status_counts": {
            st: sum(1 for s in scored if s["status"] == st)
            for st in ("complete", "partial", "failed")
        },
        "total_api_calls": sum(s["api_calls"] for s in scored),
        "total_latency_ms": round(tot_lat, 2),
        "total_est_cost_inr": round(tot_cost, 6),
    }


def _run_live_suite(
    cases: list[dict[str, Any]],
    archs: list[ArchitectureId],
    models: list[str],
    *,
    budget_cap_inr: float,
    out_path: Path | None,
) -> int:
    from app.config import PROJECT_ROOT, get_settings
    from app.engine.model_first_engine import run_model_first_experiment
    from app.linguistics.lexical_store import LexicalStore
    from app.providers.sarvam import SarvamClient

    settings = get_settings()
    if not settings.allow_live_inference or not settings.has_sarvam_api_key:
        raise RuntimeError(
            "Live inference requires ALLOW_LIVE_INFERENCE=true and SARVAM_API_KEY in .env."
        )

    provider = SarvamClient(settings)
    db_path = PROJECT_ROOT / settings.lexicon_db_path
    seed_path = PROJECT_ROOT / settings.seed_lexicon_path
    store = LexicalStore(db_path if db_path.exists() else ":memory:")
    if store.count_entries("L1") == 0 and seed_path.exists():
        store.load_seed_json(seed_path)

    spent = 0.0
    runs: dict[str, Any] = {}
    aborted = False
    try:
        for model_id in models:
            for arch in archs:
                key = f"{model_id}::{arch.value}"
                case_results: list[dict[str, Any]] = []
                scored_rows: list[dict[str, Any]] = []
                for case in cases:
                    if spent >= budget_cap_inr:
                        aborted = True
                        print(f"BUDGET_CAP_STOP reached: spent={spent:.6f} >= {budget_cap_inr:.2f}")
                        break
                    res = run_model_first_experiment(
                        case["urdu"],
                        architecture=arch,
                        provider=provider,
                        store=store,
                        model_id=model_id,
                        ghazal_context=case.get("ghazal_context"),
                        experimental_model_first=True,
                        experiment_id=f"mf_live_{case['id']}",
                    )
                    sc = score_model_first_result(case, res)
                    c_cost = float(res.estimated_cost_inr or 0.0)
                    spent += c_cost
                    scored_rows.append(sc)
                    case_results.append(
                        {
                            "case_id": case["id"],
                            "category": case["category"],
                            "urdu": case["urdu"],
                            "expected_deva": case["expected_deva"],
                            "expected_roman": case["expected_roman"],
                            "got_deva": res.devanagari,
                            "got_roman": res.roman,
                            "score": sc,
                            "validation_issues": [i.model_dump() for i in res.validation_issues],
                            "unresolved_spans": res.unresolved_spans,
                            "input_tokens": res.input_tokens,
                            "output_tokens": res.output_tokens,
                            "reasoning_tokens": res.reasoning_tokens,
                            "metadata": res.metadata,
                        }
                    )
                runs[key] = {
                    "model_id": model_id,
                    "architecture": arch.value,
                    "summary": aggregate_scores(scored_rows),
                    "cases": case_results,
                }
                print(
                    f"[{key}] both={runs[key]['summary']['exact_sher_both']} "
                    f"words_d={runs[key]['summary']['exact_words_deva']} "
                    f"words_r={runs[key]['summary']['exact_words_roman']} "
                    f"hom={runs[key]['summary']['homograph_key_hits']} "
                    f"err_cases={runs[key]['summary']['validation_error_cases']} "
                    f"cost=₹{runs[key]['summary']['total_est_cost_inr']:.6f}"
                )
                if out_path is not None:
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    out_path.write_text(
                        json.dumps(
                            {
                                "suite": str(DEFAULT_SUITE_PATH),
                                "total_cases": len(cases),
                                "budget_cap_inr": budget_cap_inr,
                                "total_spent_est_inr": round(spent, 6),
                                "aborted_for_budget": aborted,
                                "runs": runs,
                            },
                            indent=2,
                            ensure_ascii=False,
                        ),
                        encoding="utf-8",
                    )
                if aborted:
                    break
            if aborted:
                break
    finally:
        store.close()

    report = {
        "suite": str(DEFAULT_SUITE_PATH),
        "total_cases": len(cases),
        "budget_cap_inr": budget_cap_inr,
        "total_spent_est_inr": round(spent, 6),
        "aborted_for_budget": aborted,
        "runs": runs,
    }
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Saved report -> {out_path}")
    print(f"TOTAL_EST_COST_INR={spent:.6f}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Harf Model-First A0–A7 Experiment Runner")
    parser.add_argument("--suite", type=Path, default=DEFAULT_SUITE_PATH)
    parser.add_argument(
        "--archs",
        default="A0,A1,A2,A3,A4,A5,A6,A7",
        help="Comma-separated architecture IDs",
    )
    parser.add_argument(
        "--models",
        default="deepseekv4.1-flash-1017,sarvam-105b",
        help="Comma-separated Sarvam-hosted model IDs",
    )
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--live", action="store_true", help="Execute live Sarvam calls (opt-in)")
    parser.add_argument(
        "--confirm-budget-inr",
        type=float,
        default=0.0,
        help="Hard INR ceiling required when --live is passed",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("local_cache/model_first_eval_v1.json"),
        help="Output JSON path (gitignored local_cache recommended)",
    )
    parser.add_argument("--dry-run", action="store_true", default=False)
    args = parser.parse_args()

    cases = load_regression_suite(args.suite)
    archs = [ArchitectureId(x.strip().upper()) for x in args.archs.split(",") if x.strip()]
    models = [x.strip() for x in args.models.split(",") if x.strip()]

    if args.live and not args.dry_run:
        if args.confirm_budget_inr <= 0:
            parser.error("--live requires --confirm-budget-inr > 0")
        return _run_live_suite(
            cases,
            archs,
            models,
            budget_cap_inr=args.confirm_budget_inr,
            out_path=args.out,
        )

    estimate = estimate_suite_cost_inr(cases, archs, models, repeat_runs=args.repeats)
    print(json.dumps(estimate, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
