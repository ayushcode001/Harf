"""Controlled, cached, budget-capped M5 experiments (H0–H4 + 12-case Prism order test).

NEVER reads or transmits data/private/Harf_Reference/.
All raw responses & ledger live in gitignored local_cache/m5_experiments/.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from evaluation.experiments.budget_cache import ExperimentCacheAndLedger  # noqa: E402

from app.config import Settings  # noqa: E402
from app.engine.hybrid_pipeline import PipelineMode, run_hybrid_pipeline  # noqa: E402
from app.linguistics.lexical_store import LexicalStore  # noqa: E402
from app.providers.sarvam import SarvamClient, SarvamProviderError  # noqa: E402

CACHE_DIR = PROJECT_ROOT / "local_cache" / "m5_experiments"
DB_PATH = PROJECT_ROOT / "local_cache" / "lexicon.sqlite3"
DEV_SHER_PATH = PROJECT_ROOT / "data" / "fixtures" / "dev_sher.json"
PROBES_PATH = PROJECT_ROOT / "evaluation" / "experiments" / "dev_probes.json"
MAX_M5_BUDGET_INR = 25.0

# 12 original permission-cleared boundary cases for Prism evaluation + order test
PRISM_BOUNDARY_CASES = [
    ("PB01", "جنبش لب", "جنبش", "لب", "IZAFAT"),
    ("PB02", "نورِ چشم دل", "چشم", "دل", "IZAFAT"),
    ("PB03", "خاک وطن", "خاک", "وطن", "IZAFAT"),
    ("PB04", "دل شاد", "دل", "شاد", "COMPOUND"),
    ("PB05", "خوں شدن", "خوں", "شدن", "COMPOUND"),
    ("PB06", "خوش حال", "خوش", "حال", "COMPOUND"),
    ("PB07", "شب و روز", "شب", "روز", "ATF"),
    ("PB08", "گل و گلزار", "گل", "گلزار", "ATF"),
    ("PB09", "علم و ادب", "علم", "ادب", "ATF"),
    ("PB10", "کتاب میز پر ہے", "کتاب", "میز", "SPACE"),
    ("PB11", "ہوا چل رہی ہے", "ہوا", "چل", "SPACE"),
    ("PB12", "غم کی شام", "غم", "کی", "SPACE"),
]


def _run_pipe_cached(
    cache: ExperimentCacheAndLedger,
    store: LexicalStore,
    provider: SarvamClient,
    *,
    tag: str,
    text: str,
    mode: PipelineMode,
    model_id: str,
    enable_l3: bool,
) -> dict[str, Any]:
    key = cache.make_key(
        {
            "tag": tag,
            "text": text,
            "mode": mode.value,
            "model_id": model_id,
            "l3": enable_l3,
        }
    )
    if mode != PipelineMode.OFFLINE:
        hit = cache.get(key)
        if hit is not None:
            return hit
        cache.check_preflight(0.10)

    res = run_hybrid_pipeline(
        text,
        mode=mode,
        store=store,
        provider=provider if mode != PipelineMode.OFFLINE else None,
        model_id=model_id,
        enable_l3_fallback=enable_l3,
        experiment_id=tag,
    )
    payload = res.model_dump(mode="json")
    if mode != PipelineMode.OFFLINE:
        meta = res.metadata
        cache.record_call(
            experiment_id=tag,
            method=f"{mode.value}:{model_id}",
            model_id=model_id,
            input_tokens=int(meta.get("input_tokens", 0)),
            output_tokens=int(meta.get("output_tokens", 0)),
            reasoning_tokens=int(meta.get("reasoning_tokens", 0)),
            estimated_cost_inr=float(meta.get("estimated_cost_inr", 0.0)),
            latency_ms=float(meta.get("latency_ms", 0.0)),
            status=str(meta.get("compact_status", res.status)),
            cached=False,
        )
        cache.put(key, payload)
    return payload


def _summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lats = [float(r["metadata"]["latency_ms"]) for r in rows]
    valid_compact = sum(1 for r in rows if r["metadata"].get("compact_status") in {"ok", "offline"})
    return {
        "n": len(rows),
        "complete": sum(1 for r in rows if r["status"] == "complete"),
        "partial": sum(1 for r in rows if r["status"] == "partial"),
        "valid_compact": valid_compact,
        "valid_compact_rate": round(valid_compact / len(rows), 4) if rows else 0.0,
        "unresolved_total": sum(len(r["unresolved"]) for r in rows),
        "script_leakage": sum(1 for r in rows if any("script_leakage" in w for w in r["warnings"])),
        "api_calls": sum(int(r["metadata"].get("api_calls", 0)) for r in rows),
        "in_tokens": sum(int(r["metadata"].get("input_tokens", 0)) for r in rows),
        "out_tokens": sum(int(r["metadata"].get("output_tokens", 0)) for r in rows),
        "cost_inr": round(
            sum(float(r["metadata"].get("estimated_cost_inr", 0.0)) for r in rows), 6
        ),
        "avg_latency_ms": round(statistics.mean(lats), 2) if lats else 0.0,
        "median_latency_ms": round(statistics.median(lats), 2) if lats else 0.0,
    }


def _prism_order_test(
    cache: ExperimentCacheAndLedger,
    provider: SarvamClient,
    *,
    reverse: bool,
) -> list[dict[str, Any]]:
    order_tag = "rev" if reverse else "fwd"
    criteria_items = [
        ("IZAFAT", "Persian Ezafe/Izafat linking modifier (-e-)."),
        ("COMPOUND", "Hyphenated compound without -e-."),
        ("ATF", "Waw-e-Atf construction (-o-) via written و."),
        ("SPACE", "Ordinary word separation with no connector."),
    ]
    if reverse:
        criteria_items = list(reversed(criteria_items))
    criteria = dict(criteria_items)

    out: list[dict[str, Any]] = []
    for pid, phrase, left, right, expected in PRISM_BOUNDARY_CASES:
        key = cache.make_key({"prism_m5": pid, "order": order_tag, "phrase": phrase})
        hit = cache.get(key)
        if hit is not None:
            out.append(hit)
            continue
        cache.check_preflight(0.01)
        try:
            res = provider.decide(
                state=f"Urdu phrase: {phrase}\nBoundary between '{left}' and '{right}'.",
                questions={
                    "boundary": {
                        "type": "choice",
                        "instructions": (
                            f"Which grammatical boundary joins '{left}' and '{right}' "
                            "in classical Urdu?"
                        ),
                        "criteria": criteria,
                    }
                },
                experiment_id=f"m5_prism_{order_tag}_{pid}",
            )
            ans = res.answers.get("boundary", {})
            item = {
                "pid": pid,
                "order": order_tag,
                "expected": expected,
                "choice": ans.get("choice"),
                "confidence": round(float(ans.get("confidence", 0.0)), 4),
                "correct": ans.get("choice") == expected,
                "latency_ms": res.usage.latency_ms,
                "input_tokens": res.usage.input_tokens,
                "cost_inr": res.usage.estimated_cost_inr or 0.0,
            }
            cache.record_call(
                experiment_id=f"m5_prism_{order_tag}_{pid}",
                method=f"prism_{order_tag}",
                model_id="sarvam-prism",
                input_tokens=res.usage.input_tokens,
                output_tokens=0,
                reasoning_tokens=0,
                estimated_cost_inr=res.usage.estimated_cost_inr or 0.0,
                latency_ms=res.usage.latency_ms,
                status="ok",
                cached=False,
            )
            cache.put(key, item)
            out.append(item)
        except SarvamProviderError as exc:
            out.append(
                {"pid": pid, "order": order_tag, "expected": expected, "error": exc.error_type}
            )
    return out


def main() -> int:
    settings = Settings()
    if not settings.has_sarvam_api_key:
        print("ERROR: SARVAM_API_KEY missing.", file=sys.stderr)
        return 2

    store = LexicalStore(DB_PATH)
    provider = SarvamClient(settings)
    cache = ExperimentCacheAndLedger(CACHE_DIR, max_budget_inr=MAX_M5_BUDGET_INR)

    dev_sher = json.loads(DEV_SHER_PATH.read_text(encoding="utf-8"))
    sher_text = str(dev_sher["input_urdu"])
    probes = json.loads(PROBES_PATH.read_text(encoding="utf-8"))["probes"]

    experiments = [
        ("H0", PipelineMode.OFFLINE, "none", False),
        ("H1", PipelineMode.HYBRID, "sarvam-105b", False),
        ("H2", PipelineMode.HYBRID, "deepseekv4.1-flash-1017", False),
        ("H3", PipelineMode.HYBRID_PRISM, "deepseekv4.1-flash-1017", False),
        ("H4", PipelineMode.HYBRID, "deepseekv4.1-flash-1017", True),
    ]

    dev_sher_out: dict[str, dict[str, Any]] = {}
    probe_summaries: dict[str, dict[str, Any]] = {}
    probe_details: dict[str, list[dict[str, Any]]] = {}

    for label, mode, model, l3 in experiments:
        s_res = _run_pipe_cached(
            cache,
            store,
            provider,
            tag=f"{label}_dev_sher",
            text=sher_text,
            mode=mode,
            model_id=model,
            enable_l3=l3,
        )
        dev_sher_out[label] = {
            "status": s_res["status"],
            "devanagari": s_res["devanagari"],
            "roman": s_res["roman"],
            "warnings": s_res["warnings"],
            "unresolved": s_res["unresolved"],
            "metadata": s_res["metadata"],
        }
        p_rows = []
        for p in probes:
            pr = _run_pipe_cached(
                cache,
                store,
                provider,
                tag=f"{label}_{p['id']}",
                text=str(p["urdu"]),
                mode=mode,
                model_id=model,
                enable_l3=l3,
            )
            p_rows.append(pr)
        probe_summaries[label] = _summarise(p_rows)
        probe_details[label] = [
            {
                "id": p["id"],
                "deva": r["devanagari"],
                "roman": r["roman"],
                "status": r["status"],
                "compact": r["metadata"].get("compact_status"),
                "warns": r["warnings"],
            }
            for p, r in zip(probes, p_rows, strict=True)
        ]

    # 12-case Prism evaluation + reversed-order sensitivity check
    prism_fwd = _prism_order_test(cache, provider, reverse=False)
    prism_rev = _prism_order_test(cache, provider, reverse=True)
    order_agreements = sum(
        1 for a, b in zip(prism_fwd, prism_rev, strict=True) if a.get("choice") == b.get("choice")
    )

    summary = {
        "m5_spent_inr_ex_gst": cache.spent_inr(),
        "budget_ceiling_inr": MAX_M5_BUDGET_INR,
        "dev_sher_h0_h4": dev_sher_out,
        "probes_summary": probe_summaries,
        "prism_12_fwd_correct": sum(1 for x in prism_fwd if x.get("correct")),
        "prism_12_rev_correct": sum(1 for x in prism_rev if x.get("correct")),
        "prism_order_agreement": f"{order_agreements}/12",
        "prism_fwd": prism_fwd,
        "prism_rev": prism_rev,
        "h2_vs_h1_sample_probes": probe_details["H2"][:6],
    }
    (CACHE_DIR / "m5_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
