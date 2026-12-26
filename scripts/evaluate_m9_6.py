"""Three-layer source-aligned evaluator for M9.6 (A: IR boundaries, B: rendering, C: editorial).

Aligns grammatical connectors strictly to Urdu source-token positions (never equating
unrelated word-spelling differences with Izafat/Atf boundary failures). Marks any line
whose target connectors cannot align cleanly to its source tokens as `unscorable`.

Reads ONLY local gitignored `gold_v1.jsonl` (32 poetic lines; dedication excluded).
scan_04.png is never referenced or opened.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import unicodedata
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.linguistics.unicode_utils import tokenise_misra  # noqa: E402
from app.ocr.evaluation import levenshtein_distance  # noqa: E402

REVIEW_DIR = PROJECT_ROOT / "data" / "private" / "m9_page_review"
GOLD_PATH = REVIEW_DIR / "gold_v1.jsonl"
CACHE_DIR = PROJECT_ROOT / "local_cache" / "m9_6"


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip()


def _parse_slot_sequence(
    text: str,
    *,
    iz_tok: str,
    atf_tok: str,
) -> tuple[list[str], list[str]]:
    """Parse a target line into `(word_tokens, boundary_codes_between_them)`.

    Codes: S=SPACE, I=IZAFAT, A=ATF, C=COMPOUND.
    len(boundary_codes) == max(0, len(word_tokens) - 1).
    """
    words: list[str] = []
    codes: list[str] = []
    chunks = _norm_ws(text).split()
    pat = f"({re.escape(iz_tok)}|{re.escape(atf_tok)}|-)"
    for c_idx, chunk in enumerate(chunks):
        if c_idx > 0:
            codes.append("S")
        parts = [p for p in re.split(pat, chunk) if p]
        for p in parts:
            if p == iz_tok:
                codes.append("I")
            elif p == atf_tok:
                codes.append("A")
            elif p == "-":
                codes.append("C")
            else:
                words.append(p.strip(".,!?;:'\"()"))
    # Handle edge case where standalone connector appeared surrounded by spaces.
    if len(codes) != max(0, len(words) - 1):
        return words, []
    return words, codes


def _align_urdu_to_slots(
    urdu_line: str,
    line_id: str,
    target_line: str,
    *,
    iz_tok: str,
    atf_tok: str,
) -> tuple[dict[int, str] | None, list[str], str | None]:
    """Align target connectors to Urdu source-token slots `(left_idx -> code)`.

    Accounts for written standalone `و` being folded into `A` (ATF) between left & right.
    Returns `(slot_map, target_words, unscorable_reason)`.
    """
    u_tokens = [t for t in tokenise_misra(urdu_line, line_id=line_id) if not t.is_punctuation]
    t_words, t_codes = _parse_slot_sequence(target_line, iz_tok=iz_tok, atf_tok=atf_tok)
    if not t_words or (len(t_words) > 1 and not t_codes):
        return None, t_words, "malformed_target_connectors"

    # Build expected mapping from target word index -> Urdu content-token index.
    # Whenever a standalone `و` in Urdu was folded into `A`, skip that Urdu token.
    slot_map: dict[int, str] = {}
    u_idx = 0
    t_idx = 0
    while t_idx < len(t_words) - 1 and u_idx < len(u_tokens) - 1:
        code = t_codes[t_idx]
        if code == "A" and u_tokens[u_idx + 1].is_written_conjunction and u_idx + 2 < len(u_tokens):
            slot_map[u_idx] = "A"
            u_idx += 2
            t_idx += 1
        elif (
            code == "S" and u_tokens[u_idx + 1].is_written_conjunction and u_idx + 2 < len(u_tokens)
        ):
            # Written `و` rendered as standalone `o` / `ओ` word!
            slot_map[u_idx] = "S"
            u_idx += 1
            t_idx += 1
        else:
            slot_map[u_idx] = code
            u_idx += 1
            t_idx += 1

    # Verify target ended cleanly at end of Urdu tokens.
    if u_idx != len(u_tokens) - 1 or t_idx != len(t_words) - 1:
        return (
            None,
            t_words,
            f"alignment_mismatch:u={u_idx}/{len(u_tokens) - 1},t={t_idx}/{len(t_words) - 1}",
        )
    return slot_map, t_words, None


def _prf(tp: int, fp: int, fn: int) -> dict[str, object]:
    p = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
    r = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
    f1 = (
        round(2 * p * r / (p + r), 4) if (p is not None and r is not None and (p + r) > 0) else None
    )
    return {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": r, "f1": f1}


def _count_rendered_connectors(text: str, *, iz_tok: str, atf_tok: str) -> tuple[int, int, int]:
    iz = text.count(iz_tok)
    atf = text.count(atf_tok)
    comp = text.replace(iz_tok, "").replace(atf_tok, "").count("-")
    return iz, atf, comp


def evaluate_three_layer(
    gold_rows: list[dict[str, object]],
    pred_rows_by_id: dict[str, dict[str, object]],
    *,
    label: str,
) -> dict[str, object]:
    """Run Layer A (source-aligned boundaries), B (rendering fidelity), C (editorial)."""
    poetic = [r for r in gold_rows if not r["is_dedication"]]

    # Layer A counts (source-aligned per script independently, verified against each other!)
    iz_d_tp = iz_d_fp = iz_d_fn = 0
    iz_r_tp = iz_r_fp = iz_r_fn = 0
    atf_d_tp = atf_d_fp = atf_d_fn = 0
    atf_r_tp = atf_r_fp = atf_r_fn = 0
    gold_iz_d = gold_iz_r = 0
    gold_atf_d = gold_atf_r = 0
    unscorable_lines: list[dict[str, str]] = []
    cross_script_slot_mismatches = 0

    # Layer B: connector rendering fidelity between Deva & Roman.
    render_iz_agree = 0
    render_atf_agree = 0
    render_comp_agree = 0
    render_lines_checked = 0

    # Layer C: editorial exact match + separate edit-distance metrics.
    dev_exact = rom_exact = both_exact = 0
    sher_dev: dict[str, list[bool]] = {}
    sher_rom: dict[str, list[bool]] = {}
    sher_both: dict[str, list[bool]] = {}
    total_ref_words_d = total_ref_words_r = 0
    exact_pos_words_d = exact_pos_words_r = 0
    word_edits_d = word_edits_r = 0
    char_edits_d = char_edits_r = 0
    total_ref_chars_d = total_ref_chars_r = 0

    # Track harmless apostrophe-only vs substantive mismatches.
    harmless_apos_only_rom = 0
    link_audit: list[dict[str, object]] = []

    for r in poetic:
        sid = str(r["sample_id"])
        cid = str(r["couplet_id"])
        urdu = str(r["approved_urdu"])
        gd_str = _norm_ws(str(r["approved_devanagari"]))
        gr_str = _norm_ws(str(r["approved_roman"]))
        pred = pred_rows_by_id.get(sid, {})
        pd_str = _norm_ws(str(pred.get("devanagari", pred.get("pred_devanagari", ""))))
        pr_str = _norm_ws(str(pred.get("roman", pred.get("pred_roman", ""))))

        # Layer B: rendering fidelity.
        render_lines_checked += 1
        p_iz_d, p_atf_d, p_c_d = _count_rendered_connectors(pd_str, iz_tok="-ए-", atf_tok="-ओ-")
        p_iz_r, p_atf_r, p_c_r = _count_rendered_connectors(pr_str, iz_tok="-e-", atf_tok="-o-")
        if p_iz_d == p_iz_r:
            render_iz_agree += 1
        if p_atf_d == p_atf_r:
            render_atf_agree += 1
        if p_c_d == p_c_r:
            render_comp_agree += 1

        # Layer A: align gold & pred to Urdu token slots.
        gd_slots, gd_words, err_gd = _align_urdu_to_slots(
            urdu, sid, gd_str, iz_tok="-ए-", atf_tok="-ओ-"
        )
        gr_slots, gr_words, err_gr = _align_urdu_to_slots(
            urdu, sid, gr_str, iz_tok="-e-", atf_tok="-o-"
        )
        pd_slots, pd_words, err_pd = _align_urdu_to_slots(
            urdu, sid, pd_str, iz_tok="-ए-", atf_tok="-ओ-"
        )
        pr_slots, pr_words, err_pr = _align_urdu_to_slots(
            urdu, sid, pr_str, iz_tok="-e-", atf_tok="-o-"
        )

        if any(x is not None for x in (err_gd, err_gr, err_pd, err_pr)):
            unscorable_lines.append(
                {
                    "sample_id": sid,
                    "err_gd": str(err_gd),
                    "err_gr": str(err_gr),
                    "err_pd": str(err_pd),
                    "err_pr": str(err_pr),
                }
            )
        else:
            assert (
                gd_slots is not None
                and gr_slots is not None
                and pd_slots is not None
                and pr_slots is not None
            )
            all_keys = sorted(set(gd_slots) | set(gr_slots) | set(pd_slots) | set(pr_slots))
            for k in all_keys:
                gdc = gd_slots.get(k, "S")
                grc = gr_slots.get(k, "S")
                pdc = pd_slots.get(k, "S")
                prc = pr_slots.get(k, "S")
                if pdc != prc:
                    cross_script_slot_mismatches += 1
                if gdc == "I":
                    gold_iz_d += 1
                if grc == "I":
                    gold_iz_r += 1
                if gdc == "A":
                    gold_atf_d += 1
                if grc == "A":
                    gold_atf_r += 1

                # Deva Izafat
                if gdc == "I" and pdc == "I":
                    iz_d_tp += 1
                elif gdc != "I" and pdc == "I":
                    iz_d_fp += 1
                elif gdc == "I" and pdc != "I":
                    iz_d_fn += 1
                # Rom Izafat
                if grc == "I" and prc == "I":
                    iz_r_tp += 1
                elif grc != "I" and prc == "I":
                    iz_r_fp += 1
                elif grc == "I" and prc != "I":
                    iz_r_fn += 1
                # Deva Atf
                if gdc == "A" and pdc == "A":
                    atf_d_tp += 1
                elif gdc != "A" and pdc == "A":
                    atf_d_fp += 1
                elif gdc == "A" and pdc != "A":
                    atf_d_fn += 1
                # Rom Atf
                if grc == "A" and prc == "A":
                    atf_r_tp += 1
                elif grc != "A" and prc == "A":
                    atf_r_fp += 1
                elif grc == "A" and prc != "A":
                    atf_r_fn += 1

                if "I" in (gdc, grc, pdc, prc) or "A" in (gdc, grc, pdc, prc):
                    outcome = (
                        "TP"
                        if (gdc == pdc and gdc in ("I", "A"))
                        else ("FP" if pdc in ("I", "A") else "FN")
                    )
                    link_audit.append(
                        {
                            "page": r["page"],
                            "couplet_id": cid,
                            "line_id": sid,
                            "slot_idx": k,
                            "gold_deva": gdc,
                            "pred_deva": pdc,
                            "gold_rom": grc,
                            "pred_rom": prc,
                            "outcome": outcome,
                        }
                    )

        # Layer C: editorial exact match & edit distances.
        d_ok = pd_str == gd_str
        r_ok = pr_str == gr_str
        dev_exact += int(d_ok)
        rom_exact += int(r_ok)
        both_exact += int(d_ok and r_ok)
        sher_dev.setdefault(cid, []).append(d_ok)
        sher_rom.setdefault(cid, []).append(r_ok)
        sher_both.setdefault(cid, []).append(d_ok and r_ok)

        if not r_ok and pr_str.replace("'", "").replace(".", "") == gr_str.replace("'", "").replace(
            ".", ""
        ):
            harmless_apos_only_rom += 1

        total_ref_words_d += len(gd_words)
        total_ref_words_r += len(gr_words)
        word_edits_d += levenshtein_distance(gd_words, pd_words)
        word_edits_r += levenshtein_distance(gr_words, pr_words)
        # Positional exactness (explicitly reported separately from edit distance!).
        for gw, pw in zip(gd_words, pd_words, strict=False):
            if gw == pw:
                exact_pos_words_d += 1
        for gw, pw in zip(gr_words, pr_words, strict=False):
            if gw == pw:
                exact_pos_words_r += 1
        total_ref_chars_d += len(gd_str)
        total_ref_chars_r += len(gr_str)
        char_edits_d += levenshtein_distance(gd_str, pd_str)
        char_edits_r += levenshtein_distance(gr_str, pr_str)

    summary = {
        "label": label,
        "poetic_lines": len(poetic),
        "couplets": len(sher_both),
        "layer_a_source_aligned_boundaries": {
            "gold_izafat_deva": gold_iz_d,
            "gold_izafat_rom": gold_iz_r,
            "gold_atf_deva": gold_atf_d,
            "gold_atf_rom": gold_atf_r,
            "izafat_deva": _prf(iz_d_tp, iz_d_fp, iz_d_fn),
            "izafat_rom": _prf(iz_r_tp, iz_r_fp, iz_r_fn),
            "atf_deva": _prf(atf_d_tp, atf_d_fp, atf_d_fn),
            "atf_rom": _prf(atf_r_tp, atf_r_fp, atf_r_fn),
            "cross_script_slot_mismatches": cross_script_slot_mismatches,
            "unscorable_lines_count": len(unscorable_lines),
            "unscorable_lines": unscorable_lines,
        },
        "layer_b_connector_rendering_fidelity": {
            "lines_checked": render_lines_checked,
            "izafat_count_agreement": f"{render_iz_agree}/{render_lines_checked}",
            "atf_count_agreement": f"{render_atf_agree}/{render_lines_checked}",
            "compound_count_agreement": f"{render_comp_agree}/{render_lines_checked}",
        },
        "layer_c_editorial_and_edit_metrics": {
            "dev_exact_lines": f"{dev_exact}/{len(poetic)}",
            "rom_exact_lines": f"{rom_exact}/{len(poetic)}",
            "both_exact_lines": f"{both_exact}/{len(poetic)}",
            "sher_exact_dev": f"{sum(all(v) for v in sher_dev.values())}/{len(sher_dev)}",
            "sher_exact_rom": f"{sum(all(v) for v in sher_rom.values())}/{len(sher_rom)}",
            "sher_exact_both": f"{sum(all(v) for v in sher_both.values())}/{len(sher_both)}",
            "positional_token_exactness_dev": (
                f"{exact_pos_words_d}/{total_ref_words_d} "
                f"({round(100 * exact_pos_words_d / total_ref_words_d, 2)}%)"
            ),
            "positional_token_exactness_rom": (
                f"{exact_pos_words_r}/{total_ref_words_r} "
                f"({round(100 * exact_pos_words_r / total_ref_words_r, 2)}%)"
            ),
            "word_edit_distance_dev": word_edits_d,
            "word_edit_distance_rom": word_edits_r,
            "corrections_per_100_ref_words_dev": round(100 * word_edits_d / total_ref_words_d, 2),
            "corrections_per_100_ref_words_rom": round(100 * word_edits_r / total_ref_words_r, 2),
            "char_edit_distance_dev": char_edits_d,
            "char_edit_distance_rom": char_edits_r,
            "cer_dev": round(char_edits_d / total_ref_chars_d, 4),
            "cer_rom": round(char_edits_r / total_ref_chars_r, 4),
            "harmless_apos_or_dot_only_rom_lines": harmless_apos_only_rom,
        },
    }

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (CACHE_DIR / f"{label}_3layer_private.json").write_text(
        json.dumps({"summary": summary, "link_audit": link_audit}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return summary


def write_recitation_template(
    gold_rows: list[dict[str, object]], pred_rows_by_id: dict[str, dict[str, object]]
) -> Path:
    """Create optional blank A/B/C/D human recitation review TSV (never auto-graded!)."""
    out = REVIEW_DIR / "recitation_review_template.tsv"
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(
            [
                "sample_id",
                "page",
                "couplet_id",
                "approved_urdu",
                "model_devanagari",
                "model_roman",
                "grade_deva_A_B_C_D",
                "grade_rom_A_B_C_D",
                "error_type",
                "notes",
            ]
        )
        for r in gold_rows:
            if r["is_dedication"]:
                continue
            sid = str(r["sample_id"])
            p = pred_rows_by_id.get(sid, {})
            w.writerow(
                [
                    sid,
                    r["page"],
                    r["couplet_id"],
                    r["approved_urdu"],
                    p.get("pred_devanagari", p.get("devanagari", "")),
                    p.get("pred_roman", p.get("roman", "")),
                    "",  # Never auto-assigned!
                    "",  # Never auto-assigned!
                    "",
                    "",
                ]
            )
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("eval_json", help="Path to *_eval_private.json")
    parser.add_argument("--label", required=True)
    parser.add_argument("--write-recitation-template", action="store_true")
    args = parser.parse_args()

    gold = [
        json.loads(ln) for ln in GOLD_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()
    ]
    data = json.loads(Path(args.eval_json).read_text(encoding="utf-8"))
    pred_map = {r["sample_id"]: r for r in data["rows"]}
    print(json.dumps(evaluate_three_layer(gold, pred_map, label=args.label), indent=2))
    if args.write_recitation_template:
        tpl = write_recitation_template(gold, pred_map)
        print(json.dumps({"recitation_template": str(tpl)}))


if __name__ == "__main__":
    main()
