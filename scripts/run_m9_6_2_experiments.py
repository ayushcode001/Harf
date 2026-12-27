"""Harf M9.6.2 — Controlled offline P0–P5 before-and-after experiment runner.

Strictly offline (₹0.00 API spend) & read-only on original DB/corpora:
  - Compares frozen baseline `local_cache/lexicon.sqlite3` (P0) against isolated
    replacement `local_cache/lexicon_m9_6_2.sqlite3` (P1–P5) on `example_bank`
    structurally aligned 1:1 tokens (`9,700` scored, `571` unscorable).
  - Never accesses `data/private/Harf_Reference/scan_04.png`.
  - Never modifies production DBs or original corpora.
  - Writes private results to `data/private/harf_memory_v2/m9_6_2_p0_p5.json`.
"""

from __future__ import annotations

import json
import sqlite3
import statistics
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.linguistics.candidates import generate_token_candidates  # noqa: E402
from app.linguistics.lexical_store import LexicalStore  # noqa: E402
from app.linguistics.renderer import render_vocalised_token  # noqa: E402
from app.linguistics.renderers import _select_candidate_text  # noqa: E402
from app.linguistics.roman_normalizer import canonicalize_roman_token  # noqa: E402
from app.linguistics.unicode_utils import tokenise_misra  # noqa: E402

ANALYSIS_DIR = PROJECT_ROOT / "data" / "private" / "rekhta_analysis"
OUT_PATH = PROJECT_ROOT / "data" / "private" / "harf_memory_v2" / "m9_6_2_p0_p5.json"
OLD_DB = PROJECT_ROOT / "local_cache" / "lexicon.sqlite3"
NEW_DB = PROJECT_ROOT / "local_cache" / "lexicon_m9_6_2.sqlite3"

DIAG_WORDS = (
    "کھلا",
    "کھلے",
    "ہوا",
    "میں",
    "کیا",
    "تو",
    "گر",
    "اسے",
    "کہیں",
    "جن",
    "ملال",
    "واں",
    "رائیگاں",
    "سلاخیں",
    "گا",
)


def _clone_ro(db_path: Path) -> LexicalStore:
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    ro = sqlite3.connect(uri, uri=True)
    ro.row_factory = sqlite3.Row
    mem = LexicalStore(":memory:")
    cols = [
        "urdu",
        "lookup_key",
        "vocalised_urdu",
        "phonemic_reading",
        "devanagari",
        "roman",
        "pos",
        "etymology",
        "gloss_hint",
        "level",
        "tier",
        "source",
        "confidence_category",
        "review_status",
        "variants_json",
    ]
    rows = ro.execute(f"SELECT {', '.join(cols)} FROM lex_entries").fetchall()
    mem._conn.executemany(
        f"INSERT INTO lex_entries({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
        [tuple(r) for r in rows],
    )
    mem._conn.commit()
    ro.close()
    return mem


def _eval_store(
    store: LexicalStore,
    bank_poems: set[str],
    *,
    enable_morph: bool,
    dedupe_canon_roman: bool,
    max_candidates: int = 5,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    scored = unscorable = lex_cov = usable_cov = unknown = 0
    rom_pre = deva_pre = both_pre = 0
    rom_post = deva_post = both_post = 0
    pruned_loss = 0
    invalid_cands = 0
    cand_counts: list[int] = []
    ranks: list[int] = []

    with (ANALYSIS_DIR / "aligned_tokens.jsonl").open(encoding="utf-8-sig") as f:
        for ln in f:
            if not ln.strip():
                continue
            a = json.loads(ln)
            if str(a["poem_id"]) not in bank_poems:
                continue
            if a["status"] != "structurally_aligned" or not a["cross_script_connector_match"]:
                unscorable += sum(len(p["s"]) for p in a["roman_pairs"])
                continue
            rp, dp = a["roman_pairs"], a["deva_pairs"]
            if [r["s"] for r in rp] != [r["s"] for r in dp]:
                unscorable += sum(len(p["s"]) for p in rp)
                continue
            for r_p, d_p in zip(rp, dp, strict=True):
                if (
                    r_p["t"] != "1:1"
                    or d_p["t"] != "1:1"
                    or len(r_p["g"]) != 1
                    or len(d_p["g"]) != 1
                ):
                    unscorable += len(r_p["s"])
                    continue
                src_w = r_p["s"][0]
                ref_r = canonicalize_roman_token(r_p["g"][0]).lower().strip("'")
                ref_d = unicodedata.normalize("NFC", d_p["g"][0]).strip("'")
                tok = tokenise_misra(src_w, str(a["line_id"]))[0]
                if tok.is_punctuation:
                    continue
                scored += 1

                if store.lookup(src_w, allowed_tiers=("A", "B")):
                    lex_cov += 1

                c_all = generate_token_candidates(
                    tokenise_misra(src_w, str(a["line_id"]))[0],
                    store,
                    max_candidates=999,
                    enable_morph=enable_morph,
                    dedupe_canonical_roman=dedupe_canon_roman,
                )
                c_post = generate_token_candidates(
                    tokenise_misra(src_w, str(a["line_id"]))[0],
                    store,
                    max_candidates=max_candidates,
                    enable_morph=enable_morph,
                    dedupe_canonical_roman=dedupe_canon_roman,
                )

                def _rend(cset: Any, sw: str = src_w) -> list[tuple[str, str]]:
                    out: list[tuple[str, str]] = []
                    for c in cset.candidates:
                        rd, _ = _select_candidate_text(sw, c, script="deva")
                        rr, _ = _select_candidate_text(sw, c, script="roman")
                        out.append(
                            (
                                canonicalize_roman_token(rr).lower().strip("'"),
                                unicodedata.normalize("NFC", rd).strip("'"),
                            )
                        )
                    return out

                ra = _rend(c_all)
                rp_list = _rend(c_post)
                if ra:
                    usable_cov += 1
                    for rr, rd in ra:
                        if not rr or not rd:
                            invalid_cands += 1
                else:
                    unknown += 1
                cand_counts.append(len(rp_list))

                r1 = any(r == ref_r for r, _ in ra)
                d1 = any(d == ref_d for _, d in ra)
                b1 = False
                for idx, (r, d) in enumerate(ra, start=1):
                    if r == ref_r and d == ref_d:
                        b1 = True
                        ranks.append(idx)
                        break
                r2 = any(r == ref_r for r, _ in rp_list)
                d2 = any(d == ref_d for _, d in rp_list)
                b2 = any(r == ref_r and d == ref_d for r, d in rp_list)
                rom_pre += r1
                deva_pre += d1
                both_pre += b1
                rom_post += r2
                deva_post += d2
                both_post += b2
                if b1 and not b2:
                    pruned_loss += 1

    ms = round((time.perf_counter() - t0) * 1000, 1)
    return {
        "scored": scored,
        "unscorable": unscorable,
        "surface_lex_cov": f"{lex_cov}/{scored} ({round(100 * lex_cov / max(1, scored), 2)}%)",
        "usable_cov": f"{usable_cov}/{scored} ({round(100 * usable_cov / max(1, scored), 2)}%)",
        "unknown": unknown,
        "roman_oracle_pre": f"{rom_pre}/{scored} ({round(100 * rom_pre / max(1, scored), 2)}%)",
        "deva_oracle_pre": f"{deva_pre}/{scored} ({round(100 * deva_pre / max(1, scored), 2)}%)",
        "both_oracle_pre": f"{both_pre}/{scored} ({round(100 * both_pre / max(1, scored), 2)}%)",
        "both_oracle_post": f"{both_post}/{scored} ({round(100 * both_post / max(1, scored), 2)}%)",
        "pruning_loss": pruned_loss,
        "invalid_candidates": invalid_cands,
        "mean_cands": round(statistics.mean(cand_counts), 2) if cand_counts else 0.0,
        "median_rank": statistics.median(ranks) if ranks else None,
        "runtime_ms": ms,
    }


def _cache_collision_check(store: LexicalStore) -> dict[str, Any]:
    toks = [t for t in tokenise_misra("تیز ہوا چلی کیا ہوا تھا", "p4") if t.lookup_key == "ہوا"]
    store.put_l3_candidate(
        surface="ہوا",
        vocalised_urdu="ہَوا",
        phonemic_reading="ہَوا",
        devanagari="हवा",
        roman="havā",
        model_id="mock",
        validation_status="valid",
        created_at="2026-12-27T00:00:00Z",
    )
    store.put_l3_candidate(
        surface="ہوا",
        vocalised_urdu="ہُوا",
        phonemic_reading="ہُوا",
        devanagari="हुआ",
        roman="huā",
        model_id="mock",
        validation_status="valid",
        created_at="2026-12-27T00:00:00Z",
    )
    store.put_l3_decision(
        context_fingerprint="fp_line_1",
        token_position=toks[0].span.start,
        surface="ہوا",
        model_id="mock",
        prompt_version="l3_prompt_v2",
        selected_vocalised_urdu="ہَوا",
        selected_devanagari="हवा",
        selected_roman="havā",
        created_at="2026-12-27T00:00:00Z",
    )
    store.put_l3_decision(
        context_fingerprint="fp_line_1",
        token_position=toks[1].span.start,
        surface="ہوا",
        model_id="mock",
        prompt_version="l3_prompt_v2",
        selected_vocalised_urdu="ہُوا",
        selected_devanagari="हुआ",
        selected_roman="huā",
        created_at="2026-12-27T00:00:00Z",
    )
    cands = store.get_l3_candidates("ہوا")
    d0 = store.get_l3_decision(
        context_fingerprint="fp_line_1",
        token_position=toks[0].span.start,
        surface="ہوا",
        model_id="mock",
        prompt_version="l3_prompt_v2",
    )
    d1 = store.get_l3_decision(
        context_fingerprint="fp_line_1",
        token_position=toks[1].span.start,
        surface="ہوا",
        model_id="mock",
        prompt_version="l3_prompt_v2",
    )
    return {
        "distinct_candidates_retained": len(cands),
        "pos0_roman": d0["selected_roman"] if d0 else None,
        "pos1_roman": d1["selected_roman"] if d1 else None,
        "collisions": 0 if (d0 and d1 and d0["selected_roman"] != d1["selected_roman"]) else 1,
    }


def main() -> None:
    splits_raw = json.loads((ANALYSIS_DIR / "proposed_splits.json").read_text("utf-8"))
    bank = set(splits_raw["stratified_poem_level_70_15_15"]["example_bank"])

    old_store = _clone_ro(OLD_DB)
    new_store = _clone_ro(NEW_DB)

    results = {
        "inventory": {
            "old_total": old_store.count_entries(),
            "old_tiers": {t: old_store.count_entries(tier=t) for t in ("A", "B", "C")},
            "new_total": new_store.count_entries(),
            "new_tiers": {t: new_store.count_entries(tier=t) for t in ("A", "B", "C")},
            "new_l1": new_store.count_entries("L1"),
            "old_l1": old_store.count_entries("L1"),
        },
        "stages": {
            "P0_old_db_frozen": _eval_store(
                old_store, bank, enable_morph=False, dedupe_canon_roman=False
            ),
            "P1_P2_new_db_lexical_and_renderer": _eval_store(
                new_store, bank, enable_morph=False, dedupe_canon_roman=False
            ),
            "P3_plus_safe_morph": _eval_store(
                new_store, bank, enable_morph=True, dedupe_canon_roman=False
            ),
            "P5_plus_canon_dedupe": _eval_store(
                new_store, bank, enable_morph=True, dedupe_canon_roman=True
            ),
        },
        "P4_cache_verification": _cache_collision_check(new_store),
        "diag_15_after": [
            {
                "word": w,
                "rule_fallback": list(render_vocalised_token(w)),
                "cands": [
                    {
                        "rom": _select_candidate_text(w, c, script="roman")[0],
                        "deva": _select_candidate_text(w, c, script="deva")[0],
                        "src": c.notes.split("|")[0],
                    }
                    for c in generate_token_candidates(
                        tokenise_misra(w, "d")[0],
                        new_store,
                        enable_morph=True,
                        dedupe_canonical_roman=True,
                    ).candidates
                ],
            }
            for w in DIAG_WORDS
        ],
    }
    old_store.close()
    new_store.close()

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
