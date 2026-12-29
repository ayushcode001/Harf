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
    parser.add_argument("--dry-run", action="store_true", default=True)
    args = parser.parse_args()

    cases = load_regression_suite(args.suite)
    archs = [ArchitectureId(x.strip().upper()) for x in args.archs.split(",") if x.strip()]
    models = [x.strip() for x in args.models.split(",") if x.strip()]

    estimate = estimate_suite_cost_inr(cases, archs, models, repeat_runs=args.repeats)
    print(json.dumps(estimate, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
