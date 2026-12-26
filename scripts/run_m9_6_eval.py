"""M9.6 B1 (source-addressed r and b) live reliability & repeatability evaluation.

Processes ONLY owner-authorised dev source Urdu (scan_01, scan_02, scan_03).
Never touches scan_04.png; never transmits gold targets or editorial notes.
Enforces strict ₹5.00 ex-GST M9.6 ceiling.
"""

from __future__ import annotations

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
from app.providers.sarvam import SarvamClient  # noqa: E402
from evaluate_m9_6 import evaluate_three_layer  # noqa: E402

GOLD_PATH = PROJECT_ROOT / "data" / "private" / "m9_page_review" / "gold_v1.jsonl"
OUT_DIR = PROJECT_ROOT / "local_cache" / "m9_6"
MAX_M9_6_BUDGET_INR = 5.0
REPEAT_COUPLETS = ("scan_01_C02", "scan_01_C03", "scan_03_C03")


def _run_one_couplet(
    cid: str,
    rows: list[dict[str, object]],
    *,
    store: LexicalStore,
    provider: SarvamClient,
    settings,
    exp_id: str,
) -> tuple[dict[str, dict[str, object]], dict[str, object]]:
    urdu_block = "\n".join(str(r["approved_urdu"]) for r in rows)
    t0 = time.perf_counter()
    res = run_hybrid_pipeline(
        urdu_block,
        mode=PipelineMode.HYBRID,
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
        experiment_id=exp_id,
    )
    elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
    exec_status = str(res.metadata.get("execution_status") or res.status)
    cost = float(res.metadata.get("estimated_cost_inr") or 0.0)
    d_lines = res.devanagari.splitlines()
    r_lines = res.roman.splitlines()
    pred_rows = {}
    for i, row in enumerate(rows):
        pred_rows[str(row["sample_id"])] = {
            "devanagari": d_lines[i] if i < len(d_lines) else "",
            "roman": r_lines[i] if i < len(r_lines) else "",
            "execution_status": exec_status,
            "warnings": res.warnings,
            "degraded_reasons": list(res.metadata.get("degraded_reasons") or []),
        }
    meta = {
        "couplet_id": cid,
        "execution_status": exec_status,
        "degraded_reasons": list(res.metadata.get("degraded_reasons") or []),
        "warnings": res.warnings,
        "latency_ms": elapsed,
        "estimated_cost_inr": cost,
        "devanagari": res.devanagari,
        "roman": res.roman,
    }
    return pred_rows, meta


def main() -> None:
    settings = get_settings()
    store = LexicalStore(PROJECT_ROOT / settings.lexicon_db_path)
    provider = SarvamClient(settings)
    gold = [
        json.loads(ln) for ln in GOLD_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()
    ]
    poetic = [r for r in gold if not r["is_dedication"]]

    couplets: dict[str, list[dict[str, object]]] = {}
    for r in poetic:
        couplets.setdefault(str(r["couplet_id"]), []).append(r)

    total_cost = 0.0
    total_latency = 0.0
    pred_map: dict[str, dict[str, object]] = {}
    run_log: list[dict[str, object]] = []

    for idx, cid in enumerate(sorted(couplets)):
        if idx > 0:
            time.sleep(0.85)
        if total_cost >= MAX_M9_6_BUDGET_INR - 0.5:
            raise RuntimeError("Approaching M9.6 ₹5.00 budget cap; halting.")
        p_rows, meta = _run_one_couplet(
            cid,
            couplets[cid],
            store=store,
            provider=provider,
            settings=settings,
            exp_id="m9_6_b1_pass1",
        )
        pred_map.update(p_rows)
        run_log.append(meta)
        total_cost += float(meta["estimated_cost_inr"])
        total_latency += float(meta["latency_ms"])

    # Repeatability pass 2 on the 3 hard couplets (cold vs repeated consistency).
    repeat_log: list[dict[str, object]] = []
    pass1_by_cid = {m["couplet_id"]: m for m in run_log}
    for cid in REPEAT_COUPLETS:
        time.sleep(0.85)
        if total_cost >= MAX_M9_6_BUDGET_INR - 0.25:
            break
        _, meta2 = _run_one_couplet(
            cid,
            couplets[cid],
            store=store,
            provider=provider,
            settings=settings,
            exp_id="m9_6_b1_repeat2",
        )
        total_cost += float(meta2["estimated_cost_inr"])
        total_latency += float(meta2["latency_ms"])
        m1 = pass1_by_cid[cid]
        repeat_log.append(
            {
                "couplet_id": cid,
                "status_p1": m1["execution_status"],
                "status_p2": meta2["execution_status"],
                "exact_dev_match_p1_p2": m1["devanagari"] == meta2["devanagari"],
                "exact_rom_match_p1_p2": m1["roman"] == meta2["roman"],
                "warnings_p2": meta2["warnings"],
                "cost_p2_inr": meta2["estimated_cost_inr"],
            }
        )

    summary = evaluate_three_layer(gold, pred_map, label="B1_addressed_r_and_b")
    degraded = [m for m in run_log if m["execution_status"] != "hybrid_ok"]
    invalid_r = sum(
        1
        for m in run_log
        for w in m["warnings"]
        if "invalid_r" in str(w) or "out_of_range_r" in str(w)
    )
    invalid_b = sum(
        1
        for m in run_log
        for w in m["warnings"]
        if "invalid_b" in str(w) or "missing_b" in str(w) or "out_of_range_b" in str(w)
    )
    out = {
        "summary": summary,
        "reliability": {
            "couplets_run": len(run_log),
            "hybrid_ok": len(run_log) - len(degraded),
            "hybrid_degraded": sum(
                1 for m in degraded if m["execution_status"] == "hybrid_degraded"
            ),
            "hybrid_failed": sum(1 for m in degraded if m["execution_status"] == "hybrid_failed"),
            "invalid_r_warnings": invalid_r,
            "invalid_b_warnings": invalid_b,
            "degraded_items": [
                {
                    "couplet_id": m["couplet_id"],
                    "status": m["execution_status"],
                    "reasons": m["degraded_reasons"],
                    "warnings": m["warnings"],
                }
                for m in degraded
            ],
            "repeatability_pass2": repeat_log,
            "total_latency_ms": round(total_latency, 2),
            "avg_latency_ms": round(total_latency / max(1, len(run_log) + len(repeat_log)), 2),
            "total_estimated_cost_inr": round(total_cost, 6),
        },
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "B1_reliability_summary.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (OUT_DIR / "B1_predictions_private.json").write_text(
        json.dumps(
            {"rows": [{"sample_id": k, **v} for k, v in sorted(pred_map.items())]},
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
