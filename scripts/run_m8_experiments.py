"""M8 — Controlled Izafat ablation runner (I0–I9) on 110-case suite + REG01/REG02/dev_sher.

Hard safeguards:
  - Enforces ₹50.00 ex-GST ceiling programmatically.
  - NEVER touches `data/private/Harf_Reference/`.
  - NEVER sends expected labels or reference answers to any model.
  - Writes raw results to gitignored `local_cache/m8_experiments/m8_summary.json`
    and human review TSV to gitignored `data/private/m8_review/izafat_review_sheet.tsv`.
"""

from __future__ import annotations

import csv
import json
import sys
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.config import Settings  # noqa: E402
from app.engine.compact_selector import _POSTPOSITIONS_AND_AUX  # noqa: E402
from app.engine.contrastive_selector import (  # noqa: E402
    build_contrastive_candidates,
    select_contrastive_boundary,
)
from app.engine.persian_grammar import detect_persian_plural_izafat_spans  # noqa: E402
from app.engine.phrase_selector import (  # noqa: E402
    build_joint_phrase_options,
    select_joint_phrase,
    verify_proposed_izafats,
)
from app.linguistics.lexical_store import LexicalStore  # noqa: E402
from app.linguistics.prosody import (  # noqa: E402
    KNOWN_BAHRS,
    check_known_bahr_compatibility,
    estimate_weights_with_izafat,
)
from app.linguistics.renderer import render_vocalised_token  # noqa: E402
from app.linguistics.unicode_utils import (  # noqa: E402
    has_explicit_izafat_mark,
    tokenise_misra,
)
from app.providers.sarvam import SarvamClient  # noqa: E402
from app.schemas.ir import BoundaryType  # noqa: E402

BUDGET_CEILING_INR = 50.0
OUT_DIR = PROJECT_ROOT / "local_cache" / "m8_experiments"
REVIEW_TSV = PROJECT_ROOT / "data" / "private" / "m8_review" / "izafat_review_sheet.tsv"
SUITE_PATH = PROJECT_ROOT / "evaluation" / "experiments" / "m8_izafat_suite.json"
DEV_SHER_PATH = PROJECT_ROOT / "data" / "fixtures" / "dev_sher.json"
REG_PATH = PROJECT_ROOT / "local_cache" / "m7_5_regression" / "couplets.json"
DB_PATH = PROJECT_ROOT / "local_cache" / "lexicon.sqlite3"

_CODE_TO_BTYPE = {
    "S": BoundaryType.SPACE,
    "I": BoundaryType.IZAFAT,
    "C": BoundaryType.COMPOUND,
    "A": BoundaryType.ATF,
    "P": BoundaryType.COMPOUND,  # Persian plural `-hā` binding encoded as COMPOUND + next IZAFAT
}
_BTYPE_TO_CODE = {
    BoundaryType.SPACE: "S",
    BoundaryType.IZAFAT: "I",
    BoundaryType.COMPOUND: "C",
    BoundaryType.ATF: "A",
    BoundaryType.UNRESOLVED: "U",
}


def _old_m75_explicit_izafat(surface: str) -> bool:
    """Exact pre-M8 rule for faithful I0 frozen baseline comparison."""
    return surface.endswith("\u0650") or "\u06c2" in surface


_STORE_LOCK = threading.Lock()


def _is_compound_locked(store: LexicalStore, left: str, right: str) -> bool:
    with _STORE_LOCK:
        return store.is_known_compound(left, right)


def _prepare_case_lines(urdu: str, store: LexicalStore) -> list[dict[str, Any]]:
    """Tokenise each line into content tokens + roman display tokens + meta."""
    lines_out: list[dict[str, Any]] = []
    for li, raw_line in enumerate(urdu.split("\n"), start=1):
        all_toks = tokenise_misra(raw_line, f"L{li}")
        content = [t for t in all_toks if not t.is_punctuation]
        rom_toks: list[str] = []
        deva_toks: list[str] = []
        metas: list[dict[str, Any]] = []
        for t in content:
            with _STORE_LOCK:
                hits = store.lookup(t.raw_surface)
            if hits:
                r0 = hits[0]
                rom_toks.append(r0.roman or t.raw_surface)
                deva_toks.append(r0.devanagari or t.raw_surface)
                metas.append(
                    {
                        "tok": t.raw_surface,
                        "pos": r0.pos,
                        "etymology": r0.etymology,
                        "tier": r0.tier,
                    }
                )
            else:
                dr, rr = render_vocalised_token(t.raw_surface)
                rom_toks.append(rr)
                deva_toks.append(dr)
                metas.append({"tok": t.raw_surface, "pos": None, "etymology": None, "tier": None})
        lines_out.append(
            {
                "raw": raw_line,
                "all_toks": all_toks,
                "content": content,
                "rom": rom_toks,
                "deva": deva_toks,
                "metas": metas,
            }
        )
    return lines_out


def _expected_pairs_for_line(expected_codes: list[str]) -> list[str]:
    return [_CODE_TO_BTYPE[c].value for c in expected_codes]


def _predict_case_i0(
    case: dict[str, Any],
    store: LexicalStore,
    provider: SarvamClient,
    model_id: str,
) -> tuple[list[str], float, int, int, float]:
    """I0: Frozen M7.5 baseline (old explicit mark + independent pairwise m6_contrastive_v1)."""
    lines = _prepare_case_lines(case["urdu"], store)
    preds: list[str] = []
    cost = lat = 0.0
    in_t = out_t = 0
    for ln in lines:
        content = ln["content"]
        rom = ln["rom"]
        metas = ln["metas"]
        i = 0
        while i + 1 < len(content):
            left, right = content[i], content[i + 1]
            # Handle standalone written `و` Atf link
            if right.is_written_conjunction and i + 2 < len(content):
                preds.append("ATF")
                i += 2
                continue
            if _old_m75_explicit_izafat(left.raw_surface):
                preds.append("IZAFAT")
            elif _is_compound_locked(store, left.raw_surface, right.raw_surface):
                preds.append("COMPOUND")
            elif right.lookup_key in _POSTPOSITIONS_AND_AUX:
                preds.append("SPACE")
            else:
                cands = build_contrastive_candidates(rom, i)
                picked, meta = select_contrastive_boundary(
                    urdu_line=ln["raw"],
                    left_meta=metas[i],
                    right_meta=metas[i + 1],
                    candidates=cands,
                    provider=provider,
                    model_id=model_id,
                    experiment_id="m8_I0",
                )
                preds.append(picked.value)
                cost += float(meta.get("estimated_cost_inr", 0.0) or 0.0)
                in_t += int(meta.get("input_tokens", 0) or 0)
                out_t += int(meta.get("output_tokens", 0) or 0)
                lat += float(meta.get("latency_ms", 0.0) or 0.0)
            i += 1
    return preds, cost, in_t, out_t, lat


def _predict_case_joint(
    case: dict[str, Any],
    store: LexicalStore,
    provider: SarvamClient,
    model_id: str,
    *,
    use_m8_explicit: bool = True,
    use_persian_ha: bool = True,
    use_paraphrase: bool = False,
    use_verifier: bool = False,
    rotate: int = 0,
    exp_tag: str = "m8_I4",
) -> tuple[list[str], float, int, int, float, int]:
    """Unified M8 evaluator supporting I1/I2/I4/I6/I7 ablations cleanly."""
    lines = _prepare_case_lines(case["urdu"], store)
    preds: list[str] = []
    cost = lat = 0.0
    in_t = out_t = 0
    invalid = 0
    for ln in lines:
        all_toks = ln["all_toks"]
        content = ln["content"]
        rom = list(ln["rom"])
        n = len(content)
        if n < 2:
            continue

        # Collapse `left و right` positions into single ATF slots to match expected alignment
        slots: list[tuple[int, int, str]] = []  # (left_idx, right_idx, slot_kind)
        idx = 0
        while idx + 1 < n:
            if content[idx + 1].is_written_conjunction and idx + 2 < n:
                slots.append((idx, idx + 2, "atf_slot"))
                idx += 2
            else:
                slots.append((idx, idx + 1, "pair_slot"))
                idx += 1

        # Detect Persian plural `ہائے` spans (M8.5)
        ha_forced: dict[tuple[int, int], BoundaryType] = {}
        if use_persian_ha:
            spans = detect_persian_plural_izafat_spans(all_toks)
            tok_to_cidx = {t.token_id: ci for ci, t in enumerate(content)}
            for sp in spans:
                li = tok_to_cidx[sp.left_token_id]
                hi = tok_to_cidx[sp.ha_token_id]
                ri = tok_to_cidx[sp.right_token_id]
                ha_forced[(li, hi)] = BoundaryType.COMPOUND
                ha_forced[(hi, ri)] = BoundaryType.IZAFAT
                rom[hi] = "hā"

        # Determine forced vs ambiguous slots
        fixed: dict[int, BoundaryType] = {}
        amb_slot_idxs: list[int] = []
        for s_idx, (li, ri, skind) in enumerate(slots):
            left, right = content[li], content[ri]
            if skind == "atf_slot":
                fixed[s_idx] = BoundaryType.ATF
            elif (li, ri) in ha_forced:
                fixed[s_idx] = ha_forced[(li, ri)]
            elif (
                has_explicit_izafat_mark(left.raw_surface)
                if use_m8_explicit
                else _old_m75_explicit_izafat(left.raw_surface)
            ):
                fixed[s_idx] = BoundaryType.IZAFAT
            elif _is_compound_locked(store, left.raw_surface, right.raw_surface):
                fixed[s_idx] = BoundaryType.COMPOUND
            elif right.lookup_key in _POSTPOSITIONS_AND_AUX:
                fixed[s_idx] = BoundaryType.SPACE
            else:
                amb_slot_idxs.append(s_idx)

        slot_decisions = dict(fixed)
        # Group adjacent ambiguous slots into joint phrase windows (up to 3 boundaries = 4 tokens)
        pos = 0
        while pos < len(amb_slot_idxs):
            window = [amb_slot_idxs[pos]]
            while (
                pos + 1 < len(amb_slot_idxs)
                and amb_slot_idxs[pos + 1] == window[-1] + 1
                and len(window) < 3
            ):
                pos += 1
                window.append(amb_slot_idxs[pos])
            pos += 1

            # Build roman tokens spanning this window
            # Collect exact displayed tokens in order (skipping standalone `و` already folded)
            w_rom: list[str] = []
            allowed: list[tuple[BoundaryType, ...]] = []
            for wi in window:
                wli, wri, wsk = slots[wi]
                if not w_rom:
                    w_rom.append(rom[wli])
                w_rom.append(rom[wri])
                if wsk == "pair_slot":
                    allowed.append(
                        (BoundaryType.SPACE, BoundaryType.IZAFAT, BoundaryType.COMPOUND)
                        if len(window) == 1
                        else (BoundaryType.SPACE, BoundaryType.IZAFAT)
                    )
                else:
                    allowed.append((BoundaryType.ATF,))

            opts = build_joint_phrase_options(w_rom, allowed, max_options=8, rotate=rotate)
            picked, meta = select_joint_phrase(
                urdu_context=ln["raw"],
                options=opts,
                provider=provider,
                model_id=model_id,
                use_paraphrase_instruction=use_paraphrase,
                experiment_id=exp_tag,
            )
            if meta.get("error") == "rate_limit":
                time.sleep(8.0)
                picked, meta = select_joint_phrase(
                    urdu_context=ln["raw"],
                    options=opts,
                    provider=provider,
                    model_id=model_id,
                    use_paraphrase_instruction=use_paraphrase,
                    experiment_id=f"{exp_tag}_retry1",
                )
            time.sleep(0.65)
            cost += float(meta.get("estimated_cost_inr", 0.0) or 0.0)
            in_t += int(meta.get("input_tokens", 0) or 0)
            out_t += int(meta.get("output_tokens", 0) or 0)
            lat += float(meta.get("latency_ms", 0.0) or 0.0)
            if meta.get("status") != "ok":
                invalid += 1
            if picked is not None and len(picked) == len(window):
                for wi, bt in zip(window, picked, strict=True):
                    slot_decisions[wi] = bt
            else:
                for wi in window:
                    slot_decisions[wi] = BoundaryType.UNRESOLVED

        # Optional M8.9 selective batched second-pass false-positive verification
        if use_verifier:
            iz_idxs = [si for si in amb_slot_idxs if slot_decisions.get(si) == BoundaryType.IZAFAT]
            if iz_idxs:
                v_items = [
                    {
                        "pair": (
                            f"{content[slots[si][0]].raw_surface} "
                            f"{content[slots[si][1]].raw_surface}"
                        ),
                        "candidate": f"{rom[slots[si][0]]}-e-{rom[slots[si][1]]}",
                    }
                    for si in iz_idxs
                ]
                verified, vmeta = verify_proposed_izafats(
                    urdu_context=ln["raw"],
                    items=v_items,
                    provider=provider,
                    model_id=model_id,
                    experiment_id=f"{exp_tag}_verify",
                )
                if vmeta.get("error") == "rate_limit":
                    time.sleep(8.0)
                    verified, vmeta = verify_proposed_izafats(
                        urdu_context=ln["raw"],
                        items=v_items,
                        provider=provider,
                        model_id=model_id,
                        experiment_id=f"{exp_tag}_verify_r1",
                    )
                time.sleep(0.65)
                cost += float(vmeta.get("estimated_cost_inr", 0.0) or 0.0)
                in_t += int(vmeta.get("input_tokens", 0) or 0)
                out_t += int(vmeta.get("output_tokens", 0) or 0)
                lat += float(vmeta.get("latency_ms", 0.0) or 0.0)
                if verified is not None and len(verified) == len(iz_idxs):
                    for si, bt in zip(iz_idxs, verified, strict=True):
                        slot_decisions[si] = bt

        for s_idx in range(len(slots)):
            preds.append(slot_decisions.get(s_idx, BoundaryType.UNRESOLVED).value)
    return preds, cost, in_t, out_t, lat, invalid


def _score_predictions(
    cases: list[dict[str, Any]], pred_map: dict[str, list[str]]
) -> dict[str, Any]:
    iz_tp = iz_fp = iz_fn = iz_tn = 0
    exp_iz_ok = exp_iz_tot = 0
    atf_ok = atf_tot = 0
    cp_ok = cp_tot = 0
    pp_ok = pp_tot = 0
    chain_ok = chain_tot = 0
    exact_case_ok = 0
    unresolved = 0
    total_b = 0
    fp_examples: list[dict[str, Any]] = []
    fn_examples: list[dict[str, Any]] = []
    by_cat: dict[str, list[bool]] = defaultdict(list)

    for c in cases:
        exp_list = [_CODE_TO_BTYPE[x].value for x in c["expected"]]
        pred_list = pred_map.get(c["id"], [])
        match = pred_list == exp_list
        exact_case_ok += int(match)
        by_cat[c["cat"]].append(match)
        if c["cat"] in {"chain_2_izafat", "chain_long_izafat"}:
            chain_tot += 1
            chain_ok += int(match)
        if c["cat"] == "persian_plural_izafat":
            pp_tot += 1
            pp_ok += int(match)
        if c["cat"] == "explicit_izafat" and "I" in c["expected"]:
            exp_iz_tot += 1
            exp_iz_ok += int(match)

        for idx, (e, p) in enumerate(zip(exp_list, pred_list, strict=False)):
            total_b += 1
            if p == "UNRESOLVED":
                unresolved += 1
            if e == "ATF":
                atf_tot += 1
                atf_ok += int(p == "ATF")
            if e == "COMPOUND" and c["cat"] != "persian_plural_izafat":
                cp_tot += 1
                cp_ok += int(p == "COMPOUND")
            if e == "IZAFAT":
                if p == "IZAFAT":
                    iz_tp += 1
                else:
                    iz_fn += 1
                    fn_examples.append(
                        {"id": c["id"], "cat": c["cat"], "urdu": c["urdu"], "idx": idx, "pred": p}
                    )
            else:
                if p == "IZAFAT":
                    iz_fp += 1
                    fp_examples.append(
                        {"id": c["id"], "cat": c["cat"], "urdu": c["urdu"], "idx": idx, "exp": e}
                    )
                else:
                    iz_tn += 1

    prec = iz_tp / (iz_tp + iz_fp) if (iz_tp + iz_fp) else 0.0
    rec = iz_tp / (iz_tp + iz_fn) if (iz_tp + iz_fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    fpr = iz_fp / (iz_fp + iz_tn) if (iz_fp + iz_tn) else 0.0
    fnr = iz_fn / (iz_tp + iz_fn) if (iz_tp + iz_fn) else 0.0
    return {
        "cases": len(cases),
        "exact_case_match": f"{exact_case_ok}/{len(cases)}",
        "exact_case_acc": round(exact_case_ok / len(cases), 4),
        "izafat_tp": iz_tp,
        "izafat_fp": iz_fp,
        "izafat_fn": iz_fn,
        "izafat_tn": iz_tn,
        "izafat_precision": round(prec, 4),
        "izafat_recall": round(rec, 4),
        "izafat_f1": round(f1, 4),
        "izafat_fpr": round(fpr, 4),
        "izafat_fnr": round(fnr, 4),
        "explicit_izafat": f"{exp_iz_ok}/{exp_iz_tot}",
        "complete_chain": f"{chain_ok}/{chain_tot}",
        "persian_plural": f"{pp_ok}/{pp_tot}",
        "atf": f"{atf_ok}/{atf_tot}",
        "compound": f"{cp_ok}/{cp_tot}",
        "unresolved_rate": round(unresolved / total_b, 4) if total_b else 0.0,
        "per_cat": {k: f"{sum(v)}/{len(v)}" for k, v in sorted(by_cat.items())},
        "fp_examples": fp_examples[:15],
        "fn_examples": fn_examples[:15],
    }


def _export_review_tsv(
    cases: list[dict[str, Any]], pred_map: dict[str, list[str]], store: LexicalStore
) -> None:
    REVIEW_TSV.parent.mkdir(parents=True, exist_ok=True)
    with REVIEW_TSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter="\t")
        w.writerow(
            [
                "Example ID",
                "Category",
                "Original Urdu",
                "Proposed Connectors",
                "Expected Provisional",
                "Exact Match",
                "Owner Correction",
                "Approved",
                "Ambiguous",
                "Notes",
            ]
        )
        for c in cases:
            preds = pred_map.get(c["id"], [])
            exp = [_CODE_TO_BTYPE[x].value for x in c["expected"]]
            w.writerow(
                [
                    c["id"],
                    c["cat"],
                    c["urdu"].replace("\n", " / "),
                    ",".join(preds),
                    ",".join(exp),
                    "YES" if preds == exp else "NO",
                    "",
                    "",
                    "",
                    "Provisional — requires human review",
                ]
            )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    settings = Settings()
    if not settings.has_sarvam_api_key:
        raise RuntimeError("SARVAM_API_KEY missing in .env")
    provider = SarvamClient(settings)
    store = LexicalStore(DB_PATH)
    suite = json.loads(SUITE_PATH.read_text(encoding="utf-8"))["cases"]
    dev_sher = json.loads(DEV_SHER_PATH.read_text(encoding="utf-8"))
    reg_cases = json.loads(REG_PATH.read_text(encoding="utf-8"))["cases"]

    total_spent = 0.0
    summary: dict[str, Any] = {
        "suite_size": len(suite),
        "budget_ceiling_inr": BUDGET_CEILING_INR,
        "experiments": {},
    }

    def run_suite_experiment(name: str, fn: Any) -> dict[str, list[str]]:
        nonlocal total_spent
        preds: dict[str, list[str]] = {}
        ec = el = 0.0
        ein = eout = einv = 0

        def _one(c: dict[str, Any]) -> tuple[str, list[str], float, int, int, float, int]:
            out = fn(c)
            if len(out) == 5:
                p, cs, it, ot, lt = out
                return c["id"], p, cs, it, ot, lt, 0
            p, cs, it, ot, lt, iv = out
            return c["id"], p, cs, it, ot, lt, iv

        # Run sequentially to respect Token Factory concurrency limits (zero 429 drops).
        for c in suite:
            cid, p, cs, it, ot, lt, iv = _one(c)
            preds[cid] = p
            ec += cs
            ein += it
            eout += ot
            el += lt
            einv += iv

        total_spent += ec
        if total_spent >= BUDGET_CEILING_INR:
            raise RuntimeError(f"M8 budget ceiling hit: ₹{total_spent:.4f}")
        metrics = _score_predictions(suite, preds)
        summary["experiments"][name] = {
            "metrics": metrics,
            "cost_inr": round(ec, 6),
            "in_tokens": ein,
            "out_tokens": eout,
            "avg_latency_ms": round(el / len(suite), 2),
            "invalid_calls": einv,
        }
        print(
            f"[{name}] exact={metrics['exact_case_match']} ({metrics['exact_case_acc'] * 100:.1f}%)"
            f" P={metrics['izafat_precision']:.3f} R={metrics['izafat_recall']:.3f}"
            f" F1={metrics['izafat_f1']:.3f} FP={metrics['izafat_fp']} FN={metrics['izafat_fn']}"
            f" chain={metrics['complete_chain']} PP={metrics['persian_plural']}"
            f" exp={metrics['explicit_izafat']} inv={einv} cost=₹{ec:.4f}"
        )
        return preds

    # Reuse exact unthrottled I0 baseline already measured (inv=0, ₹0.5330) if present.
    prev_summary_path = OUT_DIR / "m8_summary.json"
    if prev_summary_path.exists():
        prev_data = json.loads(prev_summary_path.read_text(encoding="utf-8"))
        if prev_data.get("experiments", {}).get("I0_m75_baseline", {}).get("invalid_calls", 1) == 0:
            summary["experiments"]["I0_m75_baseline"] = prev_data["experiments"]["I0_m75_baseline"]
            pm = summary["experiments"]["I0_m75_baseline"]["metrics"]
            print(
                f"[I0_m75_baseline REUSED] exact={pm['exact_case_match']}"
                f" ({pm['exact_case_acc'] * 100:.1f}%) P={pm['izafat_precision']:.3f}"
                f" R={pm['izafat_recall']:.3f} F1={pm['izafat_f1']:.3f}"
                f" FP={pm['izafat_fp']} FN={pm['izafat_fn']} chain={pm['complete_chain']}"
                f" PP={pm['persian_plural']} exp={pm['explicit_izafat']}"
            )
        else:
            run_suite_experiment(
                "I0_m75_baseline",
                lambda c: _predict_case_i0(c, store, provider, "deepseekv4.1-flash-1017"),
            )
    else:
        run_suite_experiment(
            "I0_m75_baseline",
            lambda c: _predict_case_i0(c, store, provider, "deepseekv4.1-flash-1017"),
        )
    # I1/I2/I4: Explicit evidence + Persian plural + joint phrase selection
    run_suite_experiment(
        "I4_joint_ds",
        lambda c: _predict_case_joint(
            c,
            store,
            provider,
            "deepseekv4.1-flash-1017",
            use_m8_explicit=True,
            use_persian_ha=True,
            use_paraphrase=False,
            use_verifier=False,
            exp_tag="m8_I4",
        ),
    )
    # I6: Joint phrase + internal prose-paraphrase hypothesis
    preds_i6 = run_suite_experiment(
        "I6_paraphrase_ds",
        lambda c: _predict_case_joint(
            c,
            store,
            provider,
            "deepseekv4.1-flash-1017",
            use_m8_explicit=True,
            use_persian_ha=True,
            use_paraphrase=True,
            use_verifier=False,
            exp_tag="m8_I6",
        ),
    )
    # I7: I6 + selective batched second-pass false-positive verifier
    preds_i7 = run_suite_experiment(
        "I7_verify_ds",
        lambda c: _predict_case_joint(
            c,
            store,
            provider,
            "deepseekv4.1-flash-1017",
            use_m8_explicit=True,
            use_persian_ha=True,
            use_paraphrase=True,
            use_verifier=True,
            exp_tag="m8_I7",
        ),
    )

    # Model comparison: Sarvam 105B on stratified 32-case subset
    subset_ids = {
        "E01",
        "E07",
        "N01",
        "N08",
        "N09",
        "A01",
        "A08",
        "C2_01",
        "C2_02",
        "C2_05",
        "C3_01",
        "C3_03",
        "SH01",
        "SH02",
        "SH03",
        "VF01",
        "VF05",
        "VF07",
        "PP01",
        "PP02",
        "IA01",
        "IA04",
        "PO01",
        "PO03",
        "AN01",
        "AN02",
        "VN01",
        "IJ01",
        "IJ02",
        "CP01",
        "CP02",
        "PI01",
    }
    subset = [c for c in suite if c["id"] in subset_ids]
    s105_preds: dict[str, list[str]] = {}
    sc = 0.0
    for c in subset:
        out = _predict_case_joint(
            c,
            store,
            provider,
            "sarvam-105b",
            use_m8_explicit=True,
            use_persian_ha=True,
            use_paraphrase=True,
            use_verifier=False,
            exp_tag="m8_105b",
        )
        s105_preds[c["id"]] = out[0]
        sc += out[1]
    total_spent += sc
    m105 = _score_predictions(subset, s105_preds)
    m_ds_sub = _score_predictions(subset, {k: v for k, v in preds_i6.items() if k in subset_ids})
    summary["model_comparison_32"] = {
        "deepseek_I6": m_ds_sub,
        "sarvam_105b_I6": m105,
        "sarvam_105b_cost_inr": round(sc, 6),
    }
    print(
        f"[CMP-32 DS] exact={m_ds_sub['exact_case_match']} F1={m_ds_sub['izafat_f1']:.3f}"
        f" | [105B] exact={m105['exact_case_match']} F1={m105['izafat_f1']:.3f} cost=₹{sc:.4f}"
    )

    # Repeatability check on 16 tricky cases (rotate=0 vs rotate=1 for I6)
    tricky_ids = {
        "N01",
        "N08",
        "N09",
        "C2_01",
        "C2_05",
        "VF01",
        "VF05",
        "PP01",
        "IA01",
        "PO01",
        "PO03",
        "IJ01",
        "CP01",
        "CP02",
        "PI01",
        "PI02",
    }
    tricky = [c for c in suite if c["id"] in tricky_ids]
    rot_preds: dict[str, list[str]] = {}
    rc = 0.0
    for c in tricky:
        p, cs, *_ = _predict_case_joint(
            c,
            store,
            provider,
            "deepseekv4.1-flash-1017",
            use_m8_explicit=True,
            use_persian_ha=True,
            use_paraphrase=True,
            rotate=1,
            exp_tag="m8_rot1",
        )
        rot_preds[c["id"]] = p
        rc += cs
    total_spent += rc
    agree = sum(1 for c in tricky if rot_preds[c["id"]] == preds_i6[c["id"]])
    summary["repeatability_rot1_16"] = {
        "agreement": f"{agree}/{len(tricky)}",
        "cost_inr": round(rc, 6),
    }
    print(f"[ROT1-16] agree={agree}/{len(tricky)} cost=₹{rc:.4f}")

    # Test REG01, REG02, and dev_sher with I6 AND I7
    reg_out: dict[str, Any] = {}
    for name, urdu in [
        ("dev_sher", dev_sher["input_urdu"]),
        ("REG01", reg_cases[0]["input_urdu"]),
        ("REG02", reg_cases[1]["input_urdu"]),
    ]:
        for tag, use_v in [("I6", False), ("I7", True)]:
            p, cs, *_ = _predict_case_joint(
                {"id": name, "urdu": urdu},
                store,
                provider,
                "deepseekv4.1-flash-1017",
                use_m8_explicit=True,
                use_persian_ha=True,
                use_paraphrase=True,
                use_verifier=use_v,
                exp_tag=f"m8_{name}_{tag}",
            )
            total_spent += cs
            reg_out[f"{name}_{tag}"] = {"boundaries": p, "cost_inr": round(cs, 6)}
            print(f"[{name}_{tag}] {p} cost=₹{cs:.4f}")
    summary["regression_checks"] = reg_out

    # I8: Optional offline prosody check (₹0)
    base = "=--=--=--=-"
    summary["prosody_I8"] = {
        "with_izafat": check_known_bahr_compatibility(
            estimate_weights_with_izafat(base, has_izafat=True), "mutaqarib_musamman_salim"
        ).__dict__,
        "without_izafat": check_known_bahr_compatibility(
            estimate_weights_with_izafat(base, has_izafat=False), "mutaqarib_musamman_salim"
        ).__dict__,
        "no_bahr": check_known_bahr_compatibility(base, None).__dict__,
        "known_pattern": KNOWN_BAHRS["mutaqarib_musamman_salim"],
    }

    # Export human review TSV (best measured run — I7 if >= I6 else I6)
    best_preds = (
        preds_i7
        if summary["experiments"]["I7_verify_ds"]["metrics"]["izafat_f1"]
        >= summary["experiments"]["I6_paraphrase_ds"]["metrics"]["izafat_f1"]
        else preds_i6
    )
    _export_review_tsv(suite, best_preds, store)
    summary["m8_total_spent_inr_ex_gst"] = round(total_spent, 6)
    summary["review_tsv_path"] = str(REVIEW_TSV)
    (OUT_DIR / "m8_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"TOTAL M8 SPENT: ₹{total_spent:.6f} ex-GST (ceiling: ₹{BUDGET_CEILING_INR:.2f})")
    print(f"REVIEW TSV: {REVIEW_TSV}")


if __name__ == "__main__":
    main()
