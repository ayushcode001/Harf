"""Harf M9.6-D2 offline audit, retrieval comparison, and example-bank discovery.

STRICTLY OFFLINE (₹0.00 API spend) & READ-ONLY:
  - Reads ONLY `data/private/harf_memory_v1/`, `data/private/rekhta_analysis/`,
    and `local_cache/lexicon.sqlite3` (`?mode=ro`, `lex_entries` L1/L2 only).
  - NEVER queries `l3_fallback_cache`.
  - NEVER accesses `data/private/Harf_Reference/scan_04.png`.
  - NEVER modifies original workbook, corpus files, or production SQLite DB.
  - Prints ONLY aggregate non-reconstructive statistics to stdout.
"""

from __future__ import annotations

import csv
import importlib
import json
import sqlite3
import sys
import unicodedata
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "backend"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "harf_memory"))

from evaluation.grammatical_retrieval import (  # noqa: E402
    AUX_VERBS,
    POSTPOSITIONS,
    LexMeta,
    retrieve_boundaries,
    window_signature,
)

from app.linguistics.roman_normalizer import canonicalize_roman_token  # noqa: E402
from app.linguistics.unicode_utils import (  # noqa: E402
    has_explicit_izafat_mark,
    is_persian_plural_izafat_token,
    is_vowel_final_izafat_candidate,
    normalise_lookup_key,
)

# Local untracked prototype loaded dynamically so CI isort matches local env.
_hm = importlib.import_module("harf_memory")
mem_key = _hm.key
proto_retrieve = _hm.retrieve

ANALYSIS_DIR = PROJECT_ROOT / "data" / "private" / "rekhta_analysis"
MEM_DIR = PROJECT_ROOT / "data" / "private" / "harf_memory_v1"
LEXICON_DB = PROJECT_ROOT / "local_cache" / "lexicon.sqlite3"
TARGET_HOMOGRAPHS = ("ہوا", "میں", "کھلا", "کھلے", "کیا", "تو", "اسے", "گر")


def _safe_tsv(val: object) -> str:
    s = str(val if val is not None else "")
    return f"'{s}" if s.startswith(("=", "+", "-", "@")) else s


def _coarse_pos(raw_pos: str) -> str:
    p = raw_pos.lower()
    if any(k in p for k in ("noun", "propn", "n_")):
        return "noun"
    if any(k in p for k in ("adj", "adv")):
        return "adj" if "adj" in p else "adv"
    if "verb" in p:
        return "verb"
    if "pron" in p:
        return "pron"
    if any(k in p for k in ("postp", "adp", "prep")):
        return "postp"
    if "conj" in p:
        return "conj"
    return "other" if p else ""


def _coarse_etym(raw_etym: str) -> str:
    e = raw_etym.lower()
    if "pers" in e:
        return "persian"
    if "arab" in e:
        return "arabic"
    if any(k in e for k in ("sansk", "prak", "hind", "indic")):
        return "indic"
    return "other" if e else ""


def _load_readonly_lexicon() -> tuple[
    dict[str, list[dict[str, str]]],
    dict[str, LexMeta],
    dict[str, list[dict[str, str]]],
]:
    uri = f"file:{LEXICON_DB.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    by_norm: dict[str, list[dict[str, str]]] = defaultdict(list)
    by_letter: dict[str, list[dict[str, str]]] = defaultdict(list)
    pos_acc: dict[str, set[str]] = defaultdict(set)
    etym_acc: dict[str, set[str]] = defaultdict(set)
    for k, level, tier, rom, deva, pos, etym in conn.execute(
        "SELECT lookup_key, level, tier, roman, devanagari, pos, etymology "
        "FROM lex_entries WHERE level IN ('L1', 'L2')"
    ).fetchall():
        nk = normalise_lookup_key(str(k or ""))
        lk = mem_key(str(k or ""))
        rec = {
            "level": str(level or ""),
            "tier": str(tier or ""),
            "roman": str(rom or ""),
            "roman_canon": canonicalize_roman_token(str(rom or "")).lower().strip("'"),
            "devanagari": unicodedata.normalize("NFC", str(deva or "")).strip("'"),
            "pos": str(pos or ""),
            "etymology": str(etym or ""),
        }
        if nk:
            by_norm[nk].append(rec)
            cp = _coarse_pos(rec["pos"])
            ce = _coarse_etym(rec["etymology"])
            if cp:
                pos_acc[nk].add(cp)
            if ce:
                etym_acc[nk].add(ce)
        if lk:
            by_letter[lk].append(rec)
    conn.close()
    lex_meta = {
        nk: LexMeta(
            pos_tags=frozenset(pos_acc.get(nk, ())),
            etymologies=frozenset(etym_acc.get(nk, ())),
            has_entry=True,
        )
        for nk in by_norm
    }
    return by_norm, lex_meta, by_letter


def _build_poem_clusters(splits_raw: dict[str, object]) -> dict[str, str]:
    """Build duplicate cluster map from exact/near-duplicate pairs inside corpus."""
    summary = json.loads(
        (ANALYSIS_DIR / "aggregate_public_summary.json").read_text(encoding="utf-8")
    )
    near_dups = summary["structural"].get("near_duplicate_poem_pairs_jacc_ge_0_5", [])
    s = splits_raw["stratified_poem_level_70_15_15"]
    all_poems = set(s["example_bank"]) | set(s["dev"]) | set(s["held_out_eval"])
    parent = {p: p for p in all_poems}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        if a in parent and b in parent:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

    for a, b, _j in near_dups:
        union(str(a), str(b))

    # Also detect exact duplicate line-set poems strictly via line sets in aligned_tokens.jsonl
    poem_sigs: dict[str, set[str]] = defaultdict(set)
    with (ANALYSIS_DIR / "aligned_tokens.jsonl").open(encoding="utf-8-sig") as f:
        for ln in f:
            if not ln.strip():
                continue
            obj = json.loads(ln)
            pid = str(obj["poem_id"])
            words = tuple(w for r in obj["roman_pairs"] for w in r["s"])
            poem_sigs[pid].add(" ".join(words))
    by_fs: dict[frozenset[str], str] = {}
    for pid in sorted(poem_sigs):
        fs = frozenset(poem_sigs[pid])
        if fs in by_fs:
            union(pid, by_fs[fs])
        else:
            by_fs[fs] = pid
    return {p: find(p) for p in all_poems}


def _audit_candidate_coverage(
    examples: list[dict[str, object]],
    lex_rows: list[dict[str, object]],
    by_letter: dict[str, list[dict[str, str]]],
) -> dict[str, object]:
    """Task 13: Compare workbook target readings against production L1/L2 SQLite DB."""
    # 1. Pronunciation examples (20 rows)
    pron_stats = Counter()
    pron_per_head: dict[str, Counter[str]] = defaultdict(Counter)
    for ex in examples:
        if ex["kind"] != "word":
            continue
        head = str(ex["head"])
        rom_raw, deva_raw = str(ex["label"]).split(" · ", 1)
        rom_raw = rom_raw.strip()
        rom_canon = canonicalize_roman_token(rom_raw).lower().strip("'")
        deva_nfc = unicodedata.normalize("NFC", deva_raw).strip("'")
        hits = by_letter.get(head, [])
        if not hits:
            outcome = "missing_word_in_lexicon"
        else:
            exact_both = any(
                h["roman"].lower().strip("'") == rom_raw.lower().strip("'")
                and h["devanagari"] == deva_nfc
                for h in hits
            )
            canon_both = any(
                h["roman_canon"] == rom_canon and h["devanagari"] == deva_nfc for h in hits
            )
            deva_only = any(h["devanagari"] == deva_nfc for h in hits)
            rom_only = any(h["roman_canon"] == rom_canon for h in hits)
            if exact_both:
                outcome = "present_exact_both"
            elif canon_both:
                outcome = "present_canon_roman_and_deva"
            elif deva_only:
                outcome = "present_deva_only_roman_diff"
            elif rom_only:
                outcome = "present_roman_only_deva_diff"
            else:
                outcome = "word_present_target_reading_missing"
        pron_stats[outcome] += 1
        pron_per_head[head][outcome] += 1

    # 2. Provisional lexical gap forms (23 forms / 24 readings)
    lex_form_stats = Counter()
    lex_reading_stats = Counter()
    for item in lex_rows:
        wk = str(item["word"])
        hits = by_letter.get(wk, [])
        lex_form_stats["word_in_prod_lex" if hits else "word_missing_in_prod_lex"] += 1
        for rd in item["readings"]:
            rr = canonicalize_roman_token(str(rd["roman"])).lower().strip("'")
            dd = unicodedata.normalize("NFC", str(rd["devanagari"])).strip("'")
            if not hits:
                lex_reading_stats["word_missing"] += 1
            elif any(h["roman_canon"] == rr and h["devanagari"] == dd for h in hits):
                lex_reading_stats["reading_present_canon"] += 1
            elif any(h["devanagari"] == dd for h in hits):
                lex_reading_stats["reading_deva_only"] += 1
            else:
                lex_reading_stats["reading_missing_word_present"] += 1

    return {
        "pronunciation_examples_20": dict(pron_stats),
        "pronunciation_per_head_counts": {k: dict(v) for k, v in sorted(pron_per_head.items())},
        "lexicon_gap_forms_23": dict(lex_form_stats),
        "lexicon_gap_readings_24": dict(lex_reading_stats),
    }


def _audit_leakage_and_retrieval(
    examples: list[dict[str, object]],
    splits_raw: dict[str, object],
    clusters: dict[str, str],
) -> dict[str, object]:
    """Task 9: Strict leakage, duplicate-cluster, split, and similarity audit."""
    s = splits_raw["stratified_poem_level_70_15_15"]
    bank = set(s["example_bank"])
    dev = set(s["dev"])
    hold = set(s["held_out_eval"])

    ex_poems = {str(e["poem"]) for e in examples}
    in_dev = len(ex_poems & dev)
    in_hold = len(ex_poems & hold)
    outside_bank = len(ex_poems - bank)

    # Check if any duplicate cluster spans across splits.
    bank_cl = {clusters.get(p, p) for p in bank}
    dev_cl = {clusters.get(p, p) for p in dev}
    hold_cl = {clusters.get(p, p) for p in hold}
    cross_split_clusters = len((bank_cl & dev_cl) | (bank_cl & hold_cl) | (dev_cl & hold_cl))

    # Check if any prototype word retrieval returns same-cluster poem or near-copy.
    word_same_cluster = 0
    word_high_overlap = 0
    for e in examples:
        if e["kind"] != "word":
            continue
        res = proto_retrieve(examples, "word", str(e["context"]), str(e["poem"]))
        q_cl = clusters.get(str(e["poem"]), str(e["poem"]))
        q_sig = window_signature(str(e["context"]))
        for m in res:
            if clusters.get(str(m["poem"]), str(m["poem"])) == q_cl:
                word_same_cluster += 1
            ratio = SequenceMatcher(
                None, q_sig, window_signature(str(m["context"])), autojunk=False
            ).ratio()
            if ratio >= 0.75:
                word_high_overlap += 1

    # Check label distribution inside examples.jsonl.
    word_labels = Counter(str(e["label"]) for e in examples if e["kind"] == "word")
    boundary_labels = Counter(str(e["label"]) for e in examples if e["kind"] == "boundary")

    return {
        "example_distinct_poems": len(ex_poems),
        "poems_in_dev": in_dev,
        "poems_in_held_out_eval": in_hold,
        "poems_outside_example_bank": outside_bank,
        "cross_split_duplicate_clusters": cross_split_clusters,
        "proto_word_same_cluster_hits": word_same_cluster,
        "proto_word_window_ratio_ge_0_75": word_high_overlap,
        "word_distinct_heads": len({e["head"] for e in examples if e["kind"] == "word"}),
        "word_distinct_labels": len(word_labels),
        "boundary_label_counts": dict(boundary_labels),
        "all_examples_api_permitted_false": all(e["api_permitted"] is False for e in examples),
        "all_examples_provisional_true": all(e["provisional"] is True for e in examples),
        "all_examples_human_pending": all(e["human"] == "Pending" for e in examples),
    }


def _evaluate_boundary_retrieval(
    examples: list[dict[str, object]],
    bank_line_lens: dict[str, int],
    clusters: dict[str, str],
    bank_poems: set[str],
    lex_meta: dict[str, LexMeta],
) -> dict[str, object]:
    """Task 10: Compare exact_head vs gram_full vs gram_no_lex (leave-one-poem-out)."""
    b_rows = []
    for e in examples:
        if e["kind"] != "boundary":
            continue
        item = dict(e)
        item["line_len"] = bank_line_lens.get(str(e["line"]), 0)
        b_rows.append(item)

    results: dict[str, dict[str, object]] = {}
    for mode in ("exact_head", "gram_full", "gram_no_lex"):
        hits = 0
        balanced = 0
        ref_in_choices = 0
        same_poem_leaks = 0
        same_cluster_leaks = 0
        unique_heads_retrieved: list[int] = []
        unique_poems_retrieved: list[int] = []
        sim_scores: list[float] = []
        total_returned = 0

        for q in b_rows:
            res = retrieve_boundaries(
                b_rows,
                query_context=str(q["context"]),
                query_poem=str(q["poem"]),
                mode=mode,  # type: ignore[arg-type]
                query_slot=int(q["slot"]),
                query_line_len=int(q["line_len"]),
                limit=4,
                max_per_head=1,
                poem_clusters=clusters,
                allowed_poems=bank_poems,
                lex_meta=lex_meta,
            )
            if res:
                hits += 1
                lbls = {str(m["label"]) for m in res}
                if len(lbls) >= 2:
                    balanced += 1
                if str(q["label"]) in lbls:
                    ref_in_choices += 1
                unique_heads_retrieved.append(len({str(m["head"]) for m in res}))
                unique_poems_retrieved.append(len({str(m["poem"]) for m in res}))
                total_returned += len(res)
                q_cl = clusters.get(str(q["poem"]), str(q["poem"]))
                for m in res:
                    if str(m["poem"]) == str(q["poem"]):
                        same_poem_leaks += 1
                    if clusters.get(str(m["poem"]), str(m["poem"])) == q_cl:
                        same_cluster_leaks += 1
                    sim_scores.append(float(m.get("_similarity", 0.0)))

        results[mode] = {
            "queries": len(b_rows),
            "queries_with_contrast": hits,
            "abstentions": len(b_rows) - hits,
            "balanced_label_queries": balanced,
            "ref_label_among_choices": ref_in_choices,
            "avg_examples_returned": round(total_returned / max(1, hits), 2),
            "avg_distinct_heads_per_query": round(
                sum(unique_heads_retrieved) / max(1, len(unique_heads_retrieved)), 2
            ),
            "avg_distinct_poems_per_query": round(
                sum(unique_poems_retrieved) / max(1, len(unique_poems_retrieved)), 2
            ),
            "mean_similarity_score": round(sum(sim_scores) / max(1, len(sim_scores)), 3),
            "same_poem_leaks": same_poem_leaks,
            "same_cluster_leaks": same_cluster_leaks,
            "note": "Retrieval coverage != linguistic accuracy.",
        }
    return results


def _discover_bank_candidates(
    examples: list[dict[str, object]],
    bank_poems: set[str],
    lex_meta: dict[str, LexMeta],
) -> tuple[dict[str, object], list[dict[str, object]]]:
    """Tasks 11 & 12: Discover unreviewed contrast candidates from example_bank ONLY."""
    existing_sigs = {window_signature(str(e["context"])) for e in examples}
    target_set = set(TARGET_HOMOGRAPHS)

    # Track candidates per target homograph (dedup by (poem, sig), diverse poems first).
    homograph_cands: dict[str, dict[str, list[dict[str, object]]]] = {
        h: defaultdict(list) for h in TARGET_HOMOGRAPHS
    }
    pos_izafat_cands: list[dict[str, object]] = []
    neg_izafat_cands: list[dict[str, object]] = []
    seen_queue_sigs: set[tuple[str, ...]] = set(existing_sigs)

    with (ANALYSIS_DIR / "aligned_tokens.jsonl").open(encoding="utf-8-sig") as f:
        for ln in f:
            if not ln.strip():
                continue
            a = json.loads(ln)
            pid = str(a["poem_id"])
            if pid not in bank_poems:
                continue
            if a["status"] != "structurally_aligned" or not a["cross_script_connector_match"]:
                continue
            rp, dp = a["roman_pairs"], a["deva_pairs"]
            if [r["s"] for r in rp] != [r["s"] for r in dp]:
                continue
            # Build 1:1 token table preserving immutable source indices.
            words: list[str] = []
            tok_info: list[tuple[str, str, str, str] | None] = []
            pos = 0
            for r_pair, d_pair in zip(rp, dp, strict=True):
                for idx_in, s_w in enumerate(r_pair["s"]):
                    sw = unicodedata.normalize("NFC", s_w.strip())
                    words.append(sw)
                    if (
                        r_pair["t"] == "1:1"
                        and d_pair["t"] == "1:1"
                        and len(r_pair["g"]) == 1
                        and len(d_pair["g"]) == 1
                        and idx_in == 0
                    ):
                        tok_info.append(
                            (
                                sw,
                                r_pair["g"][0],
                                d_pair["g"][0],
                                r_pair["e"][0] if r_pair["e"] else "",
                            )
                        )
                    else:
                        tok_info.append(None)
                    pos += 1

            # Homograph discovery uses 1:1 aligned pairs; Izafat loads from connector_inventory.
            for i, info in enumerate(tok_info):
                if info is None:
                    continue
                sw, rom_g, deva_g, _ = info
                hk = mem_key(sw)
                if hk not in target_set:
                    continue
                ctx = " ".join(words[max(0, i - 2) : i] + [f"⟦{sw}⟧"] + words[i + 1 : i + 3])
                sig = window_signature(ctx)
                if sig in seen_queue_sigs:
                    continue
                lbl = f"{rom_g} · {deva_g}"
                homograph_cands[hk][lbl].append(
                    {
                        "category": "homograph_candidate",
                        "head": hk,
                        "proposed_label": lbl,
                        "poem_id": pid,
                        "line_id": str(a["line_id"]),
                        "slot": i + 1,
                        "context": ctx,
                        "cue": f"bank_1to1:{hk}",
                    }
                )
                seen_queue_sigs.add(sig)

    # Load bank-only connector_inventory for positive Izafat & hard-negative pairs.
    conn_by_line: dict[str, dict[int, str]] = defaultdict(dict)
    with (ANALYSIS_DIR / "connector_inventory.tsv").open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            lid = str(r["line_id"])
            pid = lid.split(":", 1)[0]
            if pid not in bank_poems:
                continue
            if r.get("roman_connector") == "IZAFAT" and r.get("deva_connector") == "IZAFAT":
                conn_by_line[lid][int(r["token_idx"])] = "IZAFAT"
            elif r.get("roman_connector") in {"COMPOUND", "ATF"}:
                conn_by_line[lid][int(r["token_idx"])] = str(r["roman_connector"])

    with (ANALYSIS_DIR / "aligned_tokens.jsonl").open(encoding="utf-8-sig") as f:
        for ln in f:
            if not ln.strip():
                continue
            a = json.loads(ln)
            pid = str(a["poem_id"])
            lid = str(a["line_id"])
            if pid not in bank_poems:
                continue
            if a["status"] != "structurally_aligned" or not a["cross_script_connector_match"]:
                continue
            words = [
                unicodedata.normalize("NFC", w.strip()) for r in a["roman_pairs"] for w in r["s"]
            ]
            line_conns = conn_by_line.get(lid, {})
            for i in range(len(words) - 1):
                lw, rw = words[i], words[i + 1]
                lk = normalise_lookup_key(lw)
                rk = normalise_lookup_key(rw)
                if not lk or not rk:
                    continue
                ctx = " ".join(words[max(0, i - 2) : i] + [f"⟦{lw} {rw}⟧"] + words[i + 2 : i + 4])
                sig = window_signature(ctx)
                if sig in seen_queue_sigs:
                    continue
                if line_conns.get(i) == "IZAFAT":
                    cue = (
                        "explicit_mark"
                        if has_explicit_izafat_mark(lw)
                        else "persian_plural"
                        if is_persian_plural_izafat_token(rw)
                        else "vowel_final"
                        if is_vowel_final_izafat_candidate(lw)
                        else "implicit_izafat_ref"
                    )
                    pos_izafat_cands.append(
                        {
                            "category": "positive_izafat_candidate",
                            "head": mem_key(lw),
                            "proposed_label": "IZAFAT",
                            "poem_id": pid,
                            "line_id": lid,
                            "slot": i + 1,
                            "context": ctx,
                            "cue": cue,
                        }
                    )
                    seen_queue_sigs.add(sig)
                elif (
                    i not in line_conns
                    and lk not in POSTPOSITIONS
                    and rk not in POSTPOSITIONS
                    and rk not in AUX_VERBS
                ):
                    lm = lex_meta.get(lk, LexMeta())
                    rm = lex_meta.get(rk, LexMeta())
                    # Prioritise hard negatives: adjacent noun/adj or Perso-Arabic pairs.
                    is_hard = (
                        (
                            ("noun" in lm.pos_tags or "adj" in lm.pos_tags)
                            and ("noun" in rm.pos_tags or "adj" in rm.pos_tags)
                        )
                        or (
                            bool(lm.etymologies & {"persian", "arabic"})
                            and bool(rm.etymologies & {"persian", "arabic"})
                        )
                        or has_explicit_izafat_mark(lw)
                    )
                    if is_hard:
                        neg_izafat_cands.append(
                            {
                                "category": "hard_negative_izafat_candidate",
                                "head": mem_key(lw),
                                "proposed_label": "SPACE?",
                                "poem_id": pid,
                                "line_id": lid,
                                "slot": i + 1,
                                "context": ctx,
                                "cue": "adj_noun_or_perso_arabic_no_izafat",
                            }
                        )
                        seen_queue_sigs.add(sig)

    # Select balanced, non-redundant top queue (different poems first).
    queue: list[dict[str, object]] = []
    homograph_summary: dict[str, dict[str, object]] = {}
    for h in TARGET_HOMOGRAPHS:
        lbl_map = homograph_cands[h]
        homograph_summary[h] = {
            "total_new_bank_occ": sum(len(v) for v in lbl_map.values()),
            "distinct_labels": len(lbl_map),
            "label_counts": {
                f"lbl_{idx + 1}": len(v)
                for idx, v in enumerate(sorted(lbl_map.values(), key=len, reverse=True))
            },
            "distinct_poems": len({x["poem_id"] for v in lbl_map.values() for x in v}),
        }
        # Round-robin pick up to 6 diverse-poem items per label for the review queue
        used_poems: set[str] = set()
        for lb in sorted(lbl_map):
            picked = 0
            for item in lbl_map[lb]:
                if item["poem_id"] in used_poems and picked >= 2:
                    continue
                queue.append(item)
                used_poems.add(str(item["poem_id"]))
                picked += 1
                if picked >= 5:
                    break

    # Add up to 25 positive Izafat (prioritising explicit/vowel-final/plural/unique heads)
    # and 25 hard negatives (diverse heads & poems).
    pos_sorted = sorted(
        pos_izafat_cands,
        key=lambda x: (
            0 if x["cue"] in {"explicit_mark", "persian_plural", "vowel_final"} else 1,
            x["head"],
            x["poem_id"],
        ),
    )
    used_pos_heads: set[str] = set()
    used_pos_poems: set[str] = set()
    pos_picked = 0
    for item in pos_sorted:
        if item["head"] in used_pos_heads or item["poem_id"] in used_pos_poems:
            continue
        queue.append(item)
        used_pos_heads.add(str(item["head"]))
        used_pos_poems.add(str(item["poem_id"]))
        pos_picked += 1
        if pos_picked >= 25:
            break

    used_neg_heads: set[str] = set()
    used_neg_poems: set[str] = set()
    neg_picked = 0
    for item in neg_izafat_cands:
        if item["head"] in used_neg_heads or item["poem_id"] in used_neg_poems:
            continue
        queue.append(item)
        used_neg_heads.add(str(item["head"]))
        used_neg_poems.add(str(item["poem_id"]))
        neg_picked += 1
        if neg_picked >= 25:
            break

    # Write private UTF-8-BOM review queue TSV.
    q_path = MEM_DIR / "discovery_review_queue.tsv"
    fieldnames = [
        "rank",
        "category",
        "head",
        "proposed_label",
        "cue",
        "poem_id",
        "line_id",
        "slot",
        "context",
        "human_decision",
        "reviewer_notes",
        "api_permitted",
        "provisional",
    ]
    with q_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, delimiter="\t")
        w.writeheader()
        for idx, item in enumerate(queue, start=1):
            w.writerow(
                {
                    "rank": idx,
                    **{
                        k: _safe_tsv(item.get(k, ""))
                        for k in (
                            "category",
                            "head",
                            "proposed_label",
                            "cue",
                            "poem_id",
                            "line_id",
                            "slot",
                            "context",
                        )
                    },
                    "human_decision": "Pending",
                    "reviewer_notes": "",
                    "api_permitted": "false",
                    "provisional": "true",
                }
            )

    summary = {
        "target_homographs": homograph_summary,
        "positive_izafat_total_new_bank": len(pos_izafat_cands),
        "positive_izafat_distinct_poems": len({x["poem_id"] for x in pos_izafat_cands}),
        "positive_izafat_cue_counts": dict(Counter(str(x["cue"]) for x in pos_izafat_cands)),
        "hard_negative_izafat_total_new_bank": len(neg_izafat_cands),
        "hard_negative_izafat_distinct_poems": len({x["poem_id"] for x in neg_izafat_cands}),
        "review_queue_path": str(q_path),
        "review_queue_total_rows": len(queue),
        "review_queue_by_category": dict(Counter(str(x["category"]) for x in queue)),
    }
    return summary, queue


def main() -> None:
    splits_raw = json.loads((ANALYSIS_DIR / "proposed_splits.json").read_text(encoding="utf-8"))
    bank_poems = set(splits_raw["stratified_poem_level_70_15_15"]["example_bank"])
    clusters = _build_poem_clusters(splits_raw)

    examples = [
        json.loads(ln)
        for ln in (MEM_DIR / "examples.jsonl").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    lex_rows = [
        json.loads(ln)
        for ln in (MEM_DIR / "lexicon.jsonl").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]

    bank_line_lens: dict[str, int] = {}
    with (ANALYSIS_DIR / "aligned_tokens.jsonl").open(encoding="utf-8-sig") as f:
        for ln in f:
            if not ln.strip():
                continue
            a = json.loads(ln)
            if str(a["poem_id"]) in bank_poems:
                bank_line_lens[str(a["line_id"])] = sum(len(r["s"]) for r in a["roman_pairs"])

    _by_norm, lex_meta, by_letter = _load_readonly_lexicon()

    report = {
        "leakage_and_retrieval_audit": _audit_leakage_and_retrieval(examples, splits_raw, clusters),
        "production_candidate_coverage": _audit_candidate_coverage(examples, lex_rows, by_letter),
        "boundary_retrieval_comparison": _evaluate_boundary_retrieval(
            examples, bank_line_lens, clusters, bank_poems, lex_meta
        ),
        "example_bank_discovery": _discover_bank_candidates(examples, bank_poems, lex_meta)[0],
    }
    (MEM_DIR / "m9_6_d2_analysis.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
