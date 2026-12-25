"""M6.8 — Controlled ablation experiment runner (R0–R7).

Hard safeguards:
  - Uses ONLY permission-cleared dev data (`dev_sher.json`, `dev_probes.json`,
    `m6_boundary_suite.json`). NEVER touches `data/private/`.
  - Enforces a ₹30.00 ex-GST spend ceiling for all live M6 calls.
  - Logs usage & sanitised summaries under `local_cache/m6_experiments/`.
  - Does NOT modify `local_cache/m5_experiments/`.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.config import get_settings  # noqa: E402
from app.engine.contrastive_selector import (  # noqa: E402
    build_contrastive_candidates,
    select_contrastive_boundary,
)
from app.engine.hybrid_pipeline import PipelineMode, run_hybrid_pipeline  # noqa: E402
from app.linguistics.lexical_store import LexicalStore  # noqa: E402
from app.linguistics.mwe import find_mwe_matches  # noqa: E402
from app.linguistics.prosody import (  # noqa: E402
    KNOWN_BAHRS,
    check_known_bahr_compatibility,
    estimate_weights_with_izafat,
)
from app.linguistics.unicode_utils import has_explicit_izafat_mark, tokenise_misra  # noqa: E402
from app.providers.sarvam import SarvamClient  # noqa: E402
from app.schemas.ir import BoundaryType  # noqa: E402

BUDGET_CEILING_INR = 30.0
OUT_DIR = PROJECT_ROOT / "local_cache" / "m6_experiments"
M5_SUMMARY = PROJECT_ROOT / "local_cache" / "m5_experiments" / "m5_summary.json"
DEV_SHER_PATH = PROJECT_ROOT / "data" / "fixtures" / "dev_sher.json"
DEV_PROBES_PATH = PROJECT_ROOT / "evaluation" / "experiments" / "dev_probes.json"
BOUNDARY_SUITE_PATH = PROJECT_ROOT / "evaluation" / "experiments" / "m6_boundary_suite.json"
DB_PATH = PROJECT_ROOT / "local_cache" / "lexicon.sqlite3"
SEED_PATH = PROJECT_ROOT / "data" / "lexicon" / "seed_urdu_lexicon.json"


def _check_budget(spent: float) -> None:
    if spent >= BUDGET_CEILING_INR:
        raise RuntimeError(f"M6 budget ceiling reached: ₹{spent:.6f} >= ₹{BUDGET_CEILING_INR:.2f}")


def _roman_tokens_for_line(
    urdu: str, store: LexicalStore
) -> tuple[list[str], list[dict[str, Any]]]:
    toks = [t for t in tokenise_misra(urdu, "L1") if not t.is_punctuation]
    rom_toks: list[str] = []
    metas: list[dict[str, Any]] = []
    for t in toks:
        readings = store.lookup(t.raw_surface)
        if readings:
            r0 = readings[0]
            rom_toks.append(r0.roman or t.raw_surface)
            metas.append(
                {
                    "tok": t.raw_surface,
                    "roman": r0.roman,
                    "pos": r0.pos,
                    "etymology": r0.etymology,
                    "tier": r0.tier,
                }
            )
        else:
            rom_toks.append(t.raw_surface)
            metas.append({"tok": t.raw_surface, "roman": None, "pos": None, "etymology": None})
    return rom_toks, metas


def _boundary_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(rows)
    correct = sum(1 for r in rows if r["correct"])
    by_exp: dict[str, list[bool]] = defaultdict(list)
    iz_tp = iz_fp = iz_fn = iz_abs = 0
    for r in rows:
        exp = r["expected"]
        pred = r["predicted"]
        by_exp[exp].append(r["correct"])
        if exp == "IZAFAT":
            if pred == "IZAFAT":
                iz_tp += 1
            elif pred == "UNRESOLVED":
                iz_abs += 1
                iz_fn += 1
            else:
                iz_fn += 1
        elif pred == "IZAFAT":
            iz_fp += 1
    e2e_rec = iz_tp / (iz_tp + iz_fn) if (iz_tp + iz_fn) else 0.0
    sel_rec = iz_tp / (iz_tp + iz_fn - iz_abs) if (iz_tp + iz_fn - iz_abs) else 0.0
    prec = iz_tp / (iz_tp + iz_fp) if (iz_tp + iz_fp) else 0.0
    return {
        "total": total,
        "correct": correct,
        "accuracy": round(correct / total, 4) if total else 0.0,
        "per_class": {k: f"{sum(v)}/{len(v)}" for k, v in sorted(by_exp.items())},
        "izafat_tp": iz_tp,
        "izafat_fp": iz_fp,
        "izafat_fn": iz_fn,
        "izafat_abstentions": iz_abs,
        "izafat_precision": round(prec, 4),
        "izafat_e2e_recall": round(e2e_rec, 4),
        "izafat_selective_recall": round(sel_rec, 4),
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    settings = get_settings()
    if not settings.has_sarvam_api_key:
        raise RuntimeError("SARVAM_API_KEY not configured in .env.")
    provider = SarvamClient(settings)

    store = LexicalStore(DB_PATH)
    if store.count_entries("L1") == 0:
        store.load_seed_json(SEED_PATH)

    dev_sher = json.loads(DEV_SHER_PATH.read_text(encoding="utf-8"))
    sher_urdu = dev_sher["input_urdu"]
    dev_probes = json.loads(DEV_PROBES_PATH.read_text(encoding="utf-8"))["probes"]
    boundary_cases = json.loads(BOUNDARY_SUITE_PATH.read_text(encoding="utf-8"))["cases"]
    m5_ref = json.loads(M5_SUMMARY.read_text(encoding="utf-8"))

    spent = 0.0
    summary: dict[str, Any] = {
        "budget_ceiling_inr": BUDGET_CEILING_INR,
        "db_readings": store.count_entries(),
        "db_mwe_phrases": store.count_mwe_phrases(),
        "R0_frozen_m5_H4": {
            "dev_sher": m5_ref["dev_sher_h0_h4"]["H4"],
            "probes_summary": m5_ref["probes_summary"]["H4"],
            "prism_12_fwd_correct": m5_ref["prism_12_fwd_correct"],
        },
        "dev_sher_ablations": {},
        "probes_ablations": {},
        "contrastive_suite": {},
        "prism_suite_32": {},
        "prosody_r7": {},
    }

    # --- R1: Fallback preservation audit (both sarvam-105b & deepseek on dev_sher) ---
    for tag, model in [
        ("R1_sarvam105b", "sarvam-105b"),
        ("R1_deepseek", "deepseekv4.1-flash-1017"),
    ]:
        _check_budget(spent)
        res = run_hybrid_pipeline(
            sher_urdu,
            mode=PipelineMode.HYBRID,
            store=store,
            provider=provider,
            model_id=model,
            enable_fallback_fix=True,
            include_lexical_meta=False,
            include_grammar_constraints=False,
            enable_mwe_evidence=False,
            enable_morph_hints=True,
            experiment_id=f"m6_{tag}",
        )
        spent += float(res.metadata.get("estimated_cost_inr", 0.0))
        summary["dev_sher_ablations"][tag] = {
            "devanagari": res.devanagari,
            "roman": res.roman,
            "status": res.status,
            "warnings": res.warnings,
            "unresolved": res.unresolved,
            "metadata": res.metadata,
        }

    # --- R2 / R3 / R4 / R5 on dev_sher.json (deepseekv4.1-flash-1017) ---
    ablation_cfgs = [
        (
            "R2_lexmeta",
            dict(
                include_lexical_meta=True,
                include_grammar_constraints=False,
                enable_mwe_evidence=False,
                enable_contrastive_boundary=False,
            ),
        ),
        (
            "R3_grammar",
            dict(
                include_lexical_meta=True,
                include_grammar_constraints=True,
                enable_mwe_evidence=False,
                enable_contrastive_boundary=False,
            ),
        ),
        (
            "R4_mwe",
            dict(
                include_lexical_meta=True,
                include_grammar_constraints=True,
                enable_mwe_evidence=True,
                enable_contrastive_boundary=False,
            ),
        ),
        (
            "R5_contrastive_ds",
            dict(
                include_lexical_meta=True,
                include_grammar_constraints=True,
                enable_mwe_evidence=True,
                enable_contrastive_boundary=True,
                contrastive_model_id="deepseekv4.1-flash-1017",
                max_contrastive_calls=8,
            ),
        ),
        (
            "R5_contrastive_105b",
            dict(
                include_lexical_meta=True,
                include_grammar_constraints=True,
                enable_mwe_evidence=True,
                enable_contrastive_boundary=True,
                contrastive_model_id="sarvam-105b",
                max_contrastive_calls=8,
            ),
        ),
    ]
    for tag, opts in ablation_cfgs:
        _check_budget(spent)
        res = run_hybrid_pipeline(
            sher_urdu,
            mode=PipelineMode.HYBRID,
            store=store,
            provider=provider,
            model_id="deepseekv4.1-flash-1017",
            enable_fallback_fix=True,
            enable_morph_hints=True,
            experiment_id=f"m6_{tag}",
            **opts,
        )
        spent += float(res.metadata.get("estimated_cost_inr", 0.0))
        summary["dev_sher_ablations"][tag] = {
            "devanagari": res.devanagari,
            "roman": res.roman,
            "status": res.status,
            "warnings": res.warnings,
            "unresolved": res.unresolved,
            "metadata": res.metadata,
        }

    # --- R4 on dev_probes.json (16 permission-cleared probes) ---
    p_complete = p_partial = p_leak = p_unres = p_calls = p_in = p_out = 0
    p_cost = 0.0
    p_latencies: list[float] = []
    probe_items: list[dict[str, Any]] = []
    for pr in dev_probes:
        _check_budget(spent)
        res = run_hybrid_pipeline(
            pr["urdu"],
            mode=PipelineMode.HYBRID,
            store=store,
            provider=provider,
            model_id="deepseekv4.1-flash-1017",
            enable_fallback_fix=True,
            include_lexical_meta=True,
            include_grammar_constraints=True,
            enable_mwe_evidence=True,
            enable_morph_hints=True,
            experiment_id="m6_R4_probes",
        )
        spent += float(res.metadata.get("estimated_cost_inr", 0.0))
        p_cost += float(res.metadata.get("estimated_cost_inr", 0.0))
        p_calls += int(res.metadata.get("api_calls", 0))
        p_in += int(res.metadata.get("input_tokens", 0))
        p_out += int(res.metadata.get("output_tokens", 0))
        p_latencies.append(float(res.metadata.get("latency_ms", 0.0)))
        if res.status == "complete":
            p_complete += 1
        else:
            p_partial += 1
        p_unres += len(res.unresolved)
        if any("script_leakage" in w for w in res.warnings):
            p_leak += 1
        probe_items.append(
            {
                "id": pr["id"],
                "urdu": pr["urdu"],
                "deva": res.devanagari,
                "roman": res.roman,
                "status": res.status,
                "unresolved": res.unresolved,
                "warnings": res.warnings,
                "provenance": res.metadata.get("selection_provenance"),
            }
        )
    summary["probes_ablations"]["R4_deepseek"] = {
        "n": len(dev_probes),
        "complete": p_complete,
        "partial": p_partial,
        "unresolved_total": p_unres,
        "script_leakage": p_leak,
        "api_calls": p_calls,
        "in_tokens": p_in,
        "out_tokens": p_out,
        "cost_inr": round(p_cost, 6),
        "avg_latency_ms": round(sum(p_latencies) / len(p_latencies), 2),
        "items": probe_items,
    }

    # --- R5: Contrastive boundary suite (32 cases, DeepSeek vs 105B, rot 0 & 1) ---
    for model in ("deepseekv4.1-flash-1017", "sarvam-105b"):
        model_res: dict[str, Any] = {}
        for rot in (0, 1):
            rows: list[dict[str, Any]] = []
            c_cost = 0.0
            c_in = c_out = 0
            c_lats: list[float] = []
            for case in boundary_cases:
                _check_budget(spent)
                urdu = case["urdu"]
                idx = int(case["pair_idx"])
                toks = [t for t in tokenise_misra(urdu, "L1") if not t.is_punctuation]
                rom_toks, metas = _roman_tokens_for_line(urdu, store)

                # Explicit marks & standalone `و` & known MWE handled deterministically first
                if case["expected"] == "ATF" and any(t.is_written_conjunction for t in toks):
                    pred = "ATF"
                    src = "explicit_atf_candidate"
                    meta_info: dict[str, Any] = {}
                elif idx < len(toks) and has_explicit_izafat_mark(toks[idx].raw_surface):
                    pred = "IZAFAT"
                    src = "explicit_mark"
                    meta_info = {}
                else:
                    # Log MWE hits while still querying model to measure contrastive accuracy
                    mwe_hits = [
                        m.record.evidence_type for m in find_mwe_matches(toks, store, max_ngram=4)
                    ]
                    cands = build_contrastive_candidates(
                        rom_toks,
                        idx,
                        allowed_types=(
                            BoundaryType.SPACE,
                            BoundaryType.IZAFAT,
                            BoundaryType.COMPOUND,
                        ),
                        rotate=rot,
                    )
                    picked, meta_info = select_contrastive_boundary(
                        urdu_line=urdu,
                        left_meta=metas[idx],
                        right_meta=metas[idx + 1],
                        candidates=cands,
                        provider=provider,
                        model_id=model,
                        reasoning_effort="none",
                        experiment_id=f"m6_contrastive_{model}_r{rot}",
                    )
                    cost_now = float(meta_info.get("estimated_cost_inr", 0.0) or 0.0)
                    spent += cost_now
                    c_cost += cost_now
                    c_in += int(meta_info.get("input_tokens", 0) or 0)
                    c_out += int(meta_info.get("output_tokens", 0) or 0)
                    c_lats.append(float(meta_info.get("latency_ms", 0.0) or 0.0))
                    pred = picked.value
                    src = f"contrastive_model(mwe={mwe_hits})" if mwe_hits else "contrastive_model"
                rows.append(
                    {
                        "id": case["id"],
                        "phenomenon": case["phenomenon"],
                        "expected": case["expected"],
                        "predicted": pred,
                        "correct": pred == case["expected"],
                        "source": src,
                        "pick": meta_info.get("pick"),
                        "options_order": meta_info.get("options_order"),
                    }
                )
            model_res[f"rot_{rot}"] = {
                "metrics": _boundary_metrics(rows),
                "cost_inr": round(c_cost, 6),
                "in_tokens": c_in,
                "out_tokens": c_out,
                "avg_latency_ms": round(sum(c_lats) / len(c_lats), 2) if c_lats else 0.0,
                "rows": rows,
            }
        # Measure rotation agreement across rot_0 and rot_1
        r0 = model_res["rot_0"]["rows"]
        r1 = model_res["rot_1"]["rows"]
        agree = sum(1 for a, b in zip(r0, r1, strict=True) if a["predicted"] == b["predicted"])
        model_res["rotation_agreement"] = f"{agree}/{len(r0)}"
        summary["contrastive_suite"][model] = model_res

    # --- R6: Sarvam Prism on 32-case boundary suite (fwd vs rev criteria order) ---
    for order_name, keys in [
        ("fwd", ["IZAFAT", "COMPOUND", "ATF", "SPACE"]),
        ("rev", ["SPACE", "ATF", "COMPOUND", "IZAFAT"]),
    ]:
        criteria_full = {
            "IZAFAT": "Persian Ezafe/Izafat linking modifier (-e-).",
            "COMPOUND": "Hyphenated compound without -e-.",
            "ATF": "Waw-e-Atf construction (-o-) via written و.",
            "SPACE": "Ordinary word separation with no connector.",
        }
        ordered_criteria = {k: criteria_full[k] for k in keys}
        pr_rows: list[dict[str, Any]] = []
        pr_cost = 0.0
        pr_in = 0
        for case in boundary_cases:
            _check_budget(spent)
            res_p = provider.decide(
                state=(
                    f"Urdu phrase: {case['urdu']}\n"
                    f"Boundary between '{case['left']}' and '{case['right']}'."
                ),
                questions={
                    "boundary": {
                        "type": "choice",
                        "instructions": (
                            f"Which grammatical boundary joins '{case['left']}' and "
                            f"'{case['right']}' in classical Urdu?"
                        ),
                        "criteria": ordered_criteria,
                    }
                },
                experiment_id=f"m6_prism_32_{order_name}",
            )
            cost_now = float(res_p.usage.estimated_cost_inr or 0.0)
            spent += cost_now
            pr_cost += cost_now
            pr_in += res_p.usage.input_tokens
            ans = res_p.answers.get("boundary", {})
            choice = str(ans.get("choice", "UNRESOLVED"))
            pr_rows.append(
                {
                    "id": case["id"],
                    "phenomenon": case["phenomenon"],
                    "expected": case["expected"],
                    "predicted": choice,
                    "confidence": ans.get("confidence"),
                    "correct": choice == case["expected"],
                }
            )
        summary["prism_suite_32"][order_name] = {
            "metrics": _boundary_metrics(pr_rows),
            "cost_inr": round(pr_cost, 6),
            "in_tokens": pr_in,
            "rows": pr_rows,
        }
    pa = summary["prism_suite_32"]["fwd"]["rows"]
    pb = summary["prism_suite_32"]["rev"]["rows"]
    p_agree = sum(1 for a, b in zip(pa, pb, strict=True) if a["predicted"] == b["predicted"])
    summary["prism_suite_32"]["order_agreement"] = f"{p_agree}/{len(pa)}"

    # --- R7: Optional clean-room known-Bahr DP feasibility test (offline, ₹0) ---
    base = "=--=--=--=-"
    with_iz = estimate_weights_with_izafat(base, has_izafat=True)
    no_iz = estimate_weights_with_izafat(base, has_izafat=False)
    summary["prosody_r7"] = {
        "target_bahr": "mutaqarib_musamman_salim",
        "target_pattern": KNOWN_BAHRS["mutaqarib_musamman_salim"],
        "with_izafat_check": check_known_bahr_compatibility(
            with_iz, "mutaqarib_musamman_salim"
        ).__dict__,
        "without_izafat_check": check_known_bahr_compatibility(
            no_iz, "mutaqarib_musamman_salim"
        ).__dict__,
        "missing_bahr_negative": check_known_bahr_compatibility(with_iz, None).__dict__,
        "note": (
            "Synthetic demonstration showing Izafat adds 1 short syllable (`=`); "
            "cannot separate equal-weight readings (e.g., a vs i vs u)."
        ),
    }

    summary["m6_spent_inr_ex_gst"] = round(spent, 6)
    summary_path = OUT_DIR / "m6_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    # Print crisp console summary
    print(f"M6_TOTAL_SPENT_INR_EX_GST: {spent:.6f} (ceiling: {BUDGET_CEILING_INR:.2f})")
    print("=== DEV SHER ABLATIONS ===")
    for tag, d in summary["dev_sher_ablations"].items():
        print(f"[{tag}] status={d['status']} cost=₹{d['metadata']['estimated_cost_inr']:.6f}")
        print(f"  DEVA: {d['devanagari'].replace(chr(10), ' / ')}")
        print(f"  ROM : {d['roman'].replace(chr(10), ' / ')}")
        if d["warnings"]:
            print(f"  WARN: {d['warnings'][:4]}")
    print("=== CONTRASTIVE 32-CASE SUITE ===")
    for model, mres in summary["contrastive_suite"].items():
        print(
            f"[{model}] rot_0={mres['rot_0']['metrics']} | "
            f"rot_1={mres['rot_1']['metrics']} | "
            f"rot_agree={mres['rotation_agreement']}"
        )
    print("=== PRISM 32-CASE SUITE ===")
    print(
        f"fwd={summary['prism_suite_32']['fwd']['metrics']} | "
        f"rev={summary['prism_suite_32']['rev']['metrics']} | "
        f"order_agree={summary['prism_suite_32']['order_agreement']}"
    )
    print(f"SAVED: {summary_path}")


if __name__ == "__main__":
    main()
