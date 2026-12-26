"""Offline M9.5 evaluation, failure attribution, and oracle candidate recall script.

Reads ONLY local gitignored `data/private/m9_page_review/gold_v1.jsonl` (32 poetic lines
+ 1 dedication across scan_01/02/03). scan_04.png is never touched.
Prints aggregate metrics and error-bucket counts; writes detailed line-level diffs
strictly under gitignored `data/private/m9_page_review/`.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.config import get_settings  # noqa: E402
from app.linguistics.candidates import generate_token_candidates  # noqa: E402
from app.linguistics.lexical_store import LexicalStore  # noqa: E402
from app.linguistics.unicode_utils import tokenise_misra  # noqa: E402
from app.ocr.evaluation import compute_ocr_metrics, levenshtein_distance  # noqa: E402

REVIEW_DIR = PROJECT_ROOT / "data" / "private" / "m9_page_review"
GOLD_PATH = REVIEW_DIR / "gold_v1.jsonl"
CACHE_DIR = PROJECT_ROOT / "local_cache" / "m9_5"


def _load_gold() -> list[dict[str, object]]:
    return [
        json.loads(line)
        for line in GOLD_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip()


def _extract_connector_spans(text: str, *, izafat_tok: str, atf_tok: str) -> dict[str, list[int]]:
    """Extract normalized word-pair positions carrying Izāfat or Atf markers."""
    tokens = text.split()
    iz_pos: list[int] = []
    atf_pos: list[int] = []
    comp_pos: list[int] = []
    for idx, tok in enumerate(tokens):
        if izafat_tok in tok:
            # Count each occurrence inside chained forms.
            iz_pos.extend([idx] * tok.count(izafat_tok))
        if atf_tok in tok:
            atf_pos.extend([idx] * tok.count(atf_tok))
        # Hyphens not part of izafat or atf.
        stripped = tok.replace(izafat_tok, "").replace(atf_tok, "")
        if "-" in stripped:
            comp_pos.extend([idx] * stripped.count("-"))
    return {"izafat": iz_pos, "atf": atf_pos, "compound": comp_pos}


def _count_connectors(text: str, *, izafat_tok: str, atf_tok: str) -> dict[str, int]:
    iz = text.count(izafat_tok)
    atf = text.count(atf_tok)
    stripped = text.replace(izafat_tok, "").replace(atf_tok, "")
    comp = stripped.count("-")
    return {"izafat": iz, "atf": atf, "compound": comp}


def _pair_set(text: str, *, izafat_tok: str, atf_tok: str) -> dict[str, Counter[tuple[str, str]]]:
    """Extract `(left_word, right_word)` connector pairs for exact placement scoring."""
    iz_pairs: Counter[tuple[str, str]] = Counter()
    atf_pairs: Counter[tuple[str, str]] = Counter()
    comp_pairs: Counter[tuple[str, str]] = Counter()
    for chunk in text.split():
        # Split on explicit connectors while keeping marker labels.
        pattern = f"({re.escape(izafat_tok)}|{re.escape(atf_tok)}|-)"
        parts = [p for p in re.split(pattern, chunk) if p]
        for i in range(1, len(parts) - 1, 2):
            conn = parts[i]
            left = parts[i - 1].strip(".,!?;:'\"()")
            right = parts[i + 1].strip(".,!?;:'\"()")
            if not left or not right:
                continue
            if conn == izafat_tok:
                iz_pairs[(left, right)] += 1
            elif conn == atf_tok:
                atf_pairs[(left, right)] += 1
            else:
                comp_pairs[(left, right)] += 1
    return {"izafat": iz_pairs, "atf": atf_pairs, "compound": comp_pairs}


def _prf(tp: int, fp: int, fn: int) -> dict[str, object]:
    p = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
    r = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
    f1 = (
        round(2 * p * r / (p + r), 4) if (p is not None and r is not None and (p + r) > 0) else None
    )
    return {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": r, "f1": f1}


def _extract_word_tokens_flat(text: str, *, izafat_tok: str, atf_tok: str) -> list[str]:
    flat = text.replace(izafat_tok, " ").replace(atf_tok, " ").replace("-", " ")
    return [t.strip(".,!?;:'\"()") for t in flat.split() if t.strip(".,!?;:'\"()")]


def _strip_roman_diacritics_loose(s: str) -> str:
    """Loose phonetic-skeleton normaliser ONLY for separating style drift from real errors."""
    t = s.lower()
    for src, dst in (
        ("ḳh", "kh"),
        ("ġh", "gh"),
        ("ś", "sh"),
        ("š", "sh"),
        ("x", "kh"),
        ("ġ", "gh"),
        ("c", "ch"),
        ("ā", "a"),
        ("ī", "i"),
        ("ū", "u"),
        ("ṭ", "t"),
        ("ḍ", "d"),
        ("ṛ", "r"),
        ("ñ", "n"),
        ("õ", "on"),
        ("ã", "an"),
        ("ūñ", "un"),
        ("īñ", "in"),
        ("ḥ", "h"),
        ("ṣ", "s"),
        ("ẓ", "z"),
        ("ṯ", "t"),
        ("ẕ", "z"),
        ("'", ""),
        (".", ""),
    ):
        t = t.replace(src, dst)
    return t


def _strip_deva_nuqta(s: str) -> str:
    return unicodedata.normalize("NFC", s.replace("\u093c", ""))


def _nasal_count_deva(text: str) -> int:
    return text.count("\u0901") + text.count("\u0902")


def _nasal_count_rom(text: str) -> int:
    return text.count("ñ") + text.count("õ") + text.count("ã")


def _load_store() -> LexicalStore:
    settings = get_settings()
    db_path = PROJECT_ROOT / settings.lexicon_db_path
    seed_path = PROJECT_ROOT / settings.seed_lexicon_path
    store = LexicalStore(db_path if db_path.exists() else ":memory:")
    if store.count_entries("L1") == 0 and seed_path.exists():
        store.load_seed_json(seed_path)
    return store


def evaluate_predictions(
    gold: list[dict[str, object]],
    pred_map: dict[str, dict[str, str]],
    *,
    label: str,
    run_oracle: bool = False,
) -> dict[str, object]:
    poetic = [r for r in gold if not r["is_dedication"]]
    dedications = [r for r in gold if r["is_dedication"]]

    # 1. OCR evaluation (includes dedication for layout counts).
    ocr_raw_all = "\n".join(str(r["raw_ocr_urdu"]) for r in gold)
    ocr_gold_all = "\n".join(str(r["approved_urdu"]) for r in gold)
    ocr_m = compute_ocr_metrics(ocr_gold_all, ocr_raw_all)
    ocr_poetic_m = compute_ocr_metrics(
        "\n".join(str(r["approved_urdu"]) for r in poetic),
        "\n".join(str(r["raw_ocr_urdu"]) for r in poetic),
    )

    ocr_changed_lines = [
        {
            "sample_id": r["sample_id"],
            "raw_ocr_urdu": r["raw_ocr_urdu"],
            "approved_urdu": r["approved_urdu"],
            "review_focus": r["review_focus"],
            "editorial_note": r["editorial_note"],
        }
        for r in gold
        if r["raw_ocr_urdu"] != r["approved_urdu"]
    ]

    # 2. Transliteration evaluation (STRICTLY 32 poetic lines / 16 couplets).
    dev_exact_lines = 0
    rom_exact_lines = 0
    both_exact_lines = 0
    dev_nonuqta_lines = 0
    rom_loose_lines = 0
    sher_map: dict[str, list[bool]] = {}
    sher_dev_map: dict[str, list[bool]] = {}
    sher_rom_map: dict[str, list[bool]] = {}

    iz_deva_tp = iz_deva_fp = iz_deva_fn = 0
    iz_rom_tp = iz_rom_fp = iz_rom_fn = 0
    atf_deva_tp = atf_deva_fp = atf_deva_fn = 0
    atf_rom_tp = atf_rom_fp = atf_rom_fn = 0
    chained_total = chained_deva_ok = chained_rom_ok = 0

    total_gold_words_dev = 0
    total_gold_words_rom = 0
    word_exact_dev = 0
    word_exact_rom = 0
    word_edits_dev = 0
    word_edits_rom = 0

    nasal_gold_deva = nasal_pred_deva = 0
    nasal_gold_rom = nasal_pred_rom = 0
    non_canonical_rom_tokens: Counter[str] = Counter()
    degraded_chunks: set[str] = set()
    all_chunks: set[str] = set()

    oracle_total_tokens = 0
    oracle_in_store_dev = 0
    oracle_in_store_rom = 0
    oracle_in_store_any = 0
    oracle_oov = 0
    oracle_missing_rom_style = 0
    oracle_missing_dev_style = 0

    error_rows: list[dict[str, object]] = []
    store = _load_store() if run_oracle else None

    for r in poetic:
        sid = str(r["sample_id"])
        cid = str(r["couplet_id"])
        pred = pred_map.get(sid, {})
        pred_dev = _norm_ws(pred.get("devanagari", ""))
        pred_rom = _norm_ws(pred.get("roman", ""))
        gold_dev = _norm_ws(str(r["approved_devanagari"]))
        gold_rom = _norm_ws(str(r["approved_roman"]))

        exec_status = pred.get("execution_status", "")
        chunk_key = f"{r['page']}_c{pred.get('chunk_index', r.get('m9_chunk_index', ''))}"
        if exec_status:
            all_chunks.add(chunk_key)
            if exec_status != "hybrid_ok" and exec_status != "offline":
                degraded_chunks.add(chunk_key)

        d_ok = pred_dev == gold_dev
        r_ok = pred_rom == gold_rom
        b_ok = d_ok and r_ok
        dev_exact_lines += int(d_ok)
        rom_exact_lines += int(r_ok)
        both_exact_lines += int(b_ok)
        dev_nonuqta_lines += int(_strip_deva_nuqta(pred_dev) == _strip_deva_nuqta(gold_dev))
        rom_loose_lines += int(
            _strip_roman_diacritics_loose(pred_rom) == _strip_roman_diacritics_loose(gold_rom)
        )

        sher_map.setdefault(cid, []).append(b_ok)
        sher_dev_map.setdefault(cid, []).append(d_ok)
        sher_rom_map.setdefault(cid, []).append(r_ok)

        # Word-level exactness & edit distance (corrections per 100 words).
        gd_words = _extract_word_tokens_flat(gold_dev, izafat_tok="-ए-", atf_tok="-ओ-")
        pd_words = _extract_word_tokens_flat(pred_dev, izafat_tok="-ए-", atf_tok="-ओ-")
        gr_words = _extract_word_tokens_flat(gold_rom, izafat_tok="-e-", atf_tok="-o-")
        pr_words = _extract_word_tokens_flat(pred_rom, izafat_tok="-e-", atf_tok="-o-")

        total_gold_words_dev += len(gd_words)
        total_gold_words_rom += len(gr_words)
        word_edits_dev += levenshtein_distance(gd_words, pd_words)
        word_edits_rom += levenshtein_distance(gr_words, pr_words)
        for gw, pw in zip(gd_words, pd_words, strict=False):
            if gw == pw:
                word_exact_dev += 1
        for gw, pw in zip(gr_words, pr_words, strict=False):
            if gw == pw:
                word_exact_rom += 1

        # Flag non-canonical Roman symbols entering output (never flag canonical `ġh` or `ch`).
        for tok in pr_words:
            bad = any(ch in tok for ch in ("ś", "š", "x", "õ", "ã", "ḥ"))
            if not bad and re.search(r"ġ(?!h)", tok):
                bad = True
            if not bad and re.search(r"c(?!h)", tok):
                bad = True
            if bad:
                non_canonical_rom_tokens[tok] += 1

        # Exact pair-level Izāfat & Atf scoring.
        gp_d = _pair_set(gold_dev, izafat_tok="-ए-", atf_tok="-ओ-")
        pp_d = _pair_set(pred_dev, izafat_tok="-ए-", atf_tok="-ओ-")
        for k, cnt in gp_d["izafat"].items():
            matched = min(cnt, pp_d["izafat"].get(k, 0))
            iz_deva_tp += matched
            iz_deva_fn += cnt - matched
        for k, cnt in pp_d["izafat"].items():
            matched = min(cnt, gp_d["izafat"].get(k, 0))
            iz_deva_fp += cnt - matched
        for k, cnt in gp_d["atf"].items():
            matched = min(cnt, pp_d["atf"].get(k, 0))
            atf_deva_tp += matched
            atf_deva_fn += cnt - matched
        for k, cnt in pp_d["atf"].items():
            matched = min(cnt, gp_d["atf"].get(k, 0))
            atf_deva_fp += cnt - matched

        gp_r = _pair_set(gold_rom, izafat_tok="-e-", atf_tok="-o-")
        pp_r = _pair_set(pred_rom, izafat_tok="-e-", atf_tok="-o-")
        for k, cnt in gp_r["izafat"].items():
            matched = min(cnt, pp_r["izafat"].get(k, 0))
            iz_rom_tp += matched
            iz_rom_fn += cnt - matched
        for k, cnt in pp_r["izafat"].items():
            matched = min(cnt, gp_r["izafat"].get(k, 0))
            iz_rom_fp += cnt - matched
        for k, cnt in gp_r["atf"].items():
            matched = min(cnt, pp_r["atf"].get(k, 0))
            atf_rom_tp += matched
            atf_rom_fn += cnt - matched
        for k, cnt in pp_r["atf"].items():
            matched = min(cnt, gp_r["atf"].get(k, 0))
            atf_rom_fp += cnt - matched

        # Chained Izāfat (≥2 -ए- / -e- in same token).
        if any(tok.count("-ए-") >= 2 for tok in gold_dev.split()):
            chained_total += 1
            if any(tok.count("-ए-") >= 2 for tok in pred_dev.split()):
                # Check exact chained token match.
                g_chains = [t for t in gold_dev.split() if t.count("-ए-") >= 2]
                p_chains = [t for t in pred_dev.split() if t.count("-ए-") >= 2]
                if g_chains == p_chains:
                    chained_deva_ok += 1
            g_chains_r = [t for t in gold_rom.split() if t.count("-e-") >= 2]
            p_chains_r = [t for t in pred_rom.split() if t.count("-e-") >= 2]
            if g_chains_r == p_chains_r:
                chained_rom_ok += 1

        nasal_gold_deva += _nasal_count_deva(gold_dev)
        nasal_pred_deva += _nasal_count_deva(pred_dev)
        nasal_gold_rom += _nasal_count_rom(gold_rom)
        nasal_pred_rom += _nasal_count_rom(pred_rom)

        # Optional oracle candidate recall using current LexicalStore.
        oracle_details: list[dict[str, object]] = []
        if store is not None:
            u_tokens = tokenise_misra(str(r["approved_urdu"]), line_id=sid)
            u_words = [t for t in u_tokens if not t.is_punctuation]
            if len(u_words) == len(gd_words) == len(gr_words):
                for tok, gw_d, gw_r in zip(u_words, gd_words, gr_words, strict=True):
                    oracle_total_tokens += 1
                    cset = generate_token_candidates(tok, store, max_candidates=10)
                    cands = cset.candidates
                    if not cands:
                        oracle_oov += 1
                        oracle_details.append({"surface": tok.raw_surface, "status": "oov"})
                        continue
                    cand_devs = {_norm_ws(c.devanagari) for c in cands if c.devanagari}
                    cand_roms = {_norm_ws(c.roman) for c in cands if c.roman}
                    has_d = gw_d in cand_devs
                    has_r = gw_r in cand_roms
                    oracle_in_store_dev += int(has_d)
                    oracle_in_store_rom += int(has_r)
                    oracle_in_store_any += int(has_d and has_r)
                    if not has_d:
                        oracle_missing_dev_style += 1
                    if not has_r:
                        oracle_missing_rom_style += 1
                    if not (has_d and has_r):
                        oracle_details.append(
                            {
                                "surface": tok.raw_surface,
                                "gold_dev": gw_d,
                                "gold_rom": gw_r,
                                "has_dev": has_d,
                                "has_rom": has_r,
                                "cand_devs": sorted(cand_devs)[:5],
                                "cand_roms": sorted(cand_roms)[:5],
                            }
                        )

        error_rows.append(
            {
                "sample_id": sid,
                "page": r["page"],
                "pair_id": r["pair_id"],
                "raw_ocr_urdu": r["raw_ocr_urdu"],
                "approved_urdu": r["approved_urdu"],
                "pred_devanagari": pred_dev,
                "approved_devanagari": gold_dev,
                "pred_roman": pred_rom,
                "approved_roman": gold_rom,
                "dev_exact": d_ok,
                "rom_exact": r_ok,
                "execution_status": exec_status,
                "warnings": pred.get("warnings", []),
                "oracle_misses": oracle_details,
            }
        )

    sher_exact_both = sum(1 for vals in sher_map.values() if all(vals))
    sher_exact_dev = sum(1 for vals in sher_dev_map.values() if all(vals))
    sher_exact_rom = sum(1 for vals in sher_rom_map.values() if all(vals))

    summary: dict[str, object] = {
        "label": label,
        "poetic_lines": len(poetic),
        "couplets": len(sher_map),
        "dedications_excluded_from_poetry": len(dedications),
        "ocr_all_33_rows": {
            "cer_strict": ocr_m.cer_exact,
            "cer_norm": ocr_m.cer_normalized,
            "wer_strict": ocr_m.wer_exact,
            "wer_norm": ocr_m.wer_normalized,
            "lines_ref": ocr_m.ref_lines,
            "lines_hyp": ocr_m.hyp_lines,
            "changed_lines": len(ocr_changed_lines),
        },
        "ocr_poetic_32_lines": {
            "cer_strict": ocr_poetic_m.cer_exact,
            "cer_norm": ocr_poetic_m.cer_normalized,
            "wer_norm": ocr_poetic_m.wer_normalized,
        },
        "transliteration_32_lines": {
            "dev_exact_lines": f"{dev_exact_lines}/{len(poetic)}",
            "dev_exact_rate": round(dev_exact_lines / len(poetic), 4),
            "rom_exact_lines": f"{rom_exact_lines}/{len(poetic)}",
            "rom_exact_rate": round(rom_exact_lines / len(poetic), 4),
            "both_exact_lines": f"{both_exact_lines}/{len(poetic)}",
            "dev_nonuqta_lines": f"{dev_nonuqta_lines}/{len(poetic)}",
            "rom_loose_phonetic_lines": f"{rom_loose_lines}/{len(poetic)}",
            "sher_exact_dev": f"{sher_exact_dev}/{len(sher_map)}",
            "sher_exact_rom": f"{sher_exact_rom}/{len(sher_map)}",
            "sher_exact_both": f"{sher_exact_both}/{len(sher_map)}",
            "word_exact_dev_rate": round(word_exact_dev / total_gold_words_dev, 4)
            if total_gold_words_dev
            else None,
            "word_exact_rom_rate": round(word_exact_rom / total_gold_words_rom, 4)
            if total_gold_words_rom
            else None,
            "corrections_per_100_words_dev": (
                round(100 * word_edits_dev / total_gold_words_dev, 2)
                if total_gold_words_dev
                else None
            ),
            "corrections_per_100_words_rom": (
                round(100 * word_edits_rom / total_gold_words_rom, 2)
                if total_gold_words_rom
                else None
            ),
            "izafat_deva": _prf(iz_deva_tp, iz_deva_fp, iz_deva_fn),
            "izafat_rom": _prf(iz_rom_tp, iz_rom_fp, iz_rom_fn),
            "atf_deva": _prf(atf_deva_tp, atf_deva_fp, atf_deva_fn),
            "atf_rom": _prf(atf_rom_tp, atf_rom_fp, atf_rom_fn),
            "chained_izafat_deva": f"{chained_deva_ok}/{chained_total}",
            "chained_izafat_rom": f"{chained_rom_ok}/{chained_total}",
            "nasal_markers_deva": f"{nasal_pred_deva}/{nasal_gold_deva}",
            "nasal_markers_rom": f"{nasal_pred_rom}/{nasal_gold_rom}",
            "non_canonical_rom_token_occurrences": sum(non_canonical_rom_tokens.values()),
            "non_canonical_rom_unique_tokens": len(non_canonical_rom_tokens),
            "degraded_chunks": f"{len(degraded_chunks)}/{len(all_chunks)}",
        },
    }
    if run_oracle:
        summary["oracle_candidate_recall"] = {
            "aligned_tokens_checked": oracle_total_tokens,
            "oov_tokens": oracle_oov,
            "exact_dev_in_store": f"{oracle_in_store_dev}/{oracle_total_tokens}",
            "exact_rom_in_store": f"{oracle_in_store_rom}/{oracle_total_tokens}",
            "exact_both_in_store": f"{oracle_in_store_any}/{oracle_total_tokens}",
            "missing_exact_dev_form": oracle_missing_dev_style,
            "missing_exact_rom_form": oracle_missing_rom_style,
        }

    # Save detailed private artifacts (gitignored).
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (CACHE_DIR / f"{label}_eval_private.json").write_text(
        json.dumps(
            {
                "summary": summary,
                "ocr_changed_lines": ocr_changed_lines,
                "non_canonical_rom_tokens": dict(non_canonical_rom_tokens.most_common()),
                "rows": error_rows,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return summary


def write_html_diff(before_json: Path, after_json: Path, out_html: Path) -> None:
    b_data = json.loads(before_json.read_text(encoding="utf-8"))
    a_data = json.loads(after_json.read_text(encoding="utf-8"))
    b_rows = {r["sample_id"]: r for r in b_data["rows"]}
    a_rows = {r["sample_id"]: r for r in a_data["rows"]}

    parts: list[str] = []
    for sid in sorted(a_rows):
        br = b_rows.get(sid, {})
        ar = a_rows[sid]
        st = html.escape(ar.get("execution_status", ""))
        bd = html.escape(br.get("pred_devanagari", ""))
        ad = html.escape(ar["pred_devanagari"])
        gd = html.escape(ar["approved_devanagari"])
        br_r = html.escape(br.get("pred_roman", ""))
        ar_r = html.escape(ar["pred_roman"])
        gr = html.escape(ar["approved_roman"])
        parts.append(
            f"<tr>"
            f"<td><b>{html.escape(sid)}</b><br><small>{st}</small></td>"
            f"<td class='ur' dir='rtl' lang='ur'>{html.escape(ar['approved_urdu'])}</td>"
            f"<td class='deva'>{bd}<hr>{ad}<br><small>Gold: {gd}</small></td>"
            f"<td class='rom'>{br_r}<hr>{ar_r}<br><small>Gold: {gr}</small></td>"
            f"<td>{'OK' if ar['dev_exact'] else 'Δ'} / {'OK' if ar['rom_exact'] else 'Δ'}</td>"
            f"</tr>"
        )

    doc = f"""<!doctype html><html lang='en'><head><meta charset='utf-8'>
<title>Harf M9.5 — Private Before/After Report</title>
<style>
  body {{ font-family: Georgia, serif; background:#f7f3ec; color:#1e1b18; margin:1.5rem; }}
  h1 {{ color:#6b2434; font-size:1.45rem; }}
  table {{ width:100%; border-collapse:collapse; font-size:0.88rem; background:#fcfaf6; }}
  th, td {{ border:1px solid #dad0c1; padding:0.5rem; vertical-align:top; text-align:left; }}
  .ur {{
    font-family:'Noto Nastaliq Urdu',serif; font-size:1.15rem;
    line-height:2.1; text-align:right;
  }}
  .deva {{ font-family:'Noto Serif Devanagari',serif; line-height:1.65; }}
  .rom {{ font-family:'EB Garamond',Georgia,serif; line-height:1.5; }}
  hr {{ border:0; border-top:1px dashed #dad0c1; margin:0.35rem 0; }}
  small {{ color:#5c534b; }}
</style></head><body>
<h1>Harf M9.5 — Private Before/After Comparison (32 Poetic Lines)</h1>
<p>Gitignored local report. Top: M9 baseline (R0); middle: final (R3); bottom: gold_v1.</p>
<table><thead><tr><th>ID</th><th>Approved Urdu</th>
<th>Devanagari (R0 / R3 / Gold)</th><th>Roman (R0 / R3 / Gold)</th>
<th>Exact D/R</th></tr></thead>
<tbody>{"".join(parts)}</tbody></table></body></html>"""
    out_html.write_text(doc, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["baseline", "eval-file", "diff-html"])
    parser.add_argument("--label", default="R0_m9_baseline")
    parser.add_argument("--pred-file", default="")
    parser.add_argument("--oracle", action="store_true")
    parser.add_argument("--before", default="")
    parser.add_argument("--after", default="")
    parser.add_argument("--out-html", default="")
    args = parser.parse_args()

    gold = _load_gold()
    if args.action == "baseline":
        pred_map = {
            str(r["sample_id"]): {
                "devanagari": str(r["m9_devanagari"]),
                "roman": str(r["m9_roman"]),
                "execution_status": str(r["m9_execution_status"]),
                "chunk_index": str(r["m9_chunk_index"]),
                "warnings": r.get("m9_chunk_warnings", []),
            }
            for r in gold
        }
        print(
            json.dumps(
                evaluate_predictions(gold, pred_map, label=args.label, run_oracle=args.oracle),
                indent=2,
            )
        )
    elif args.action == "eval-file":
        pred_map = json.loads(Path(args.pred_file).read_text(encoding="utf-8"))
        print(
            json.dumps(
                evaluate_predictions(gold, pred_map, label=args.label, run_oracle=args.oracle),
                indent=2,
            )
        )
    elif args.action == "diff-html":
        write_html_diff(Path(args.before), Path(args.after), Path(args.out_html))
        print(json.dumps({"out_html": args.out_html}))


if __name__ == "__main__":
    main()
