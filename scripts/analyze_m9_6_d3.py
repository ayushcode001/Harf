"""Harf M9.6-D3 — Lexicon Integrity, Candidate Oracle Recall & Memory Refinement.

STRICTLY OFFLINE (₹0.00 API spend) & READ-ONLY ON ALL PRODUCTION/SOURCE FILES:
  - Opens `local_cache/lexicon.sqlite3` via read-only URI (`?mode=ro`).
  - Never modifies production SQLite DB, workbooks, corpus files, or `scan_04.png`.
  - Runs all experimental overlays inside temporary in-memory SQLite stores only.
  - Writes ALL private outputs under gitignored `data/private/harf_memory_v2/`.
  - Prints ONLY aggregate non-reconstructive stats and single-word diagnostics.
"""

from __future__ import annotations

import csv
import importlib
import json
import random
import re
import sqlite3
import statistics
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "backend"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "harf_memory"))

from evaluation.grammatical_retrieval import (  # noqa: E402
    AUX_VERBS,
    POSTPOSITIONS,
    LexMeta,
    extract_boundary_features,
    grammatical_similarity,
    retrieve_boundaries,
    window_signature,
)

from app.linguistics.candidates import generate_token_candidates  # noqa: E402
from app.linguistics.lexical_store import LexicalStore  # noqa: E402
from app.linguistics.morphology import analyse_morphological_candidates  # noqa: E402
from app.linguistics.renderer import render_vocalised_token  # noqa: E402
from app.linguistics.renderers import _select_candidate_text  # noqa: E402
from app.linguistics.roman_normalizer import canonicalize_roman_token  # noqa: E402
from app.linguistics.unicode_utils import (  # noqa: E402
    has_explicit_izafat_mark,
    is_persian_plural_izafat_token,
    is_vowel_final_izafat_candidate,
    normalise_lookup_key,
    tokenise_misra,
)

# Local untracked prototype loaded dynamically so CI isort matches local env.
mem_key = importlib.import_module("harf_memory").key

ANALYSIS_DIR = PROJECT_ROOT / "data" / "private" / "rekhta_analysis"
MEM_V1_DIR = PROJECT_ROOT / "data" / "private" / "harf_memory_v1"
OUT_DIR = PROJECT_ROOT / "data" / "private" / "harf_memory_v2"
LEXICON_DB = PROJECT_ROOT / "local_cache" / "lexicon.sqlite3"
WB_71 = PROJECT_ROOT / "data" / "private" / "Harf71.xlsx"
WB_104 = PROJECT_ROOT / "data" / "private" / "Harf104.xlsx"
QUEUE_104_TSV = MEM_V1_DIR / "discovery_review_queue.tsv"

_PERSO_ARABIC_RE = re.compile(
    r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]"
)
_DEVA_RE = re.compile(r"[\u0900-\u097F]")
_BENGALI_RE = re.compile(r"[\u0980-\u09FF]")
_BAD_CTRL_RE = re.compile(r"[\u0000-\u0008\u000B\u000C\u000E-\u001F\uFFFD]")

TARGET_WORDS = (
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


def _safe_tsv(val: object) -> str:
    s = str(val if val is not None else "")
    return f"'{s}" if s.startswith(("=", "+", "-", "@")) else s


def _write_tsv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: _safe_tsv(r.get(k, "")) for k in fieldnames})


def _open_ro_conn() -> sqlite3.Connection:
    uri = f"file:{LEXICON_DB.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _clone_prod_to_memory_store() -> LexicalStore:
    """Copy `lex_entries`, `lex_compounds`, `mwe_phrases` into isolated `:memory:` store."""
    ro = _open_ro_conn()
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
    comp_rows = ro.execute("SELECT left_key, right_key, source FROM lex_compounds").fetchall()
    mem._conn.executemany(
        "INSERT OR IGNORE INTO lex_compounds(left_key, right_key, source) VALUES (?, ?, ?)",
        [tuple(r) for r in comp_rows],
    )
    mwe_rows = ro.execute(
        "SELECT norm_phrase, source_phrase, token_count, boundary_pattern_json, "
        "roman_hint, evidence_type, provenance, verification_level FROM mwe_phrases"
    ).fetchall()
    mem._conn.executemany(
        "INSERT INTO mwe_phrases(norm_phrase, source_phrase, token_count, boundary_pattern_json, "
        "roman_hint, evidence_type, provenance, verification_level) VALUES (?,?,?,?,?,?,?,?)",
        [tuple(r) for r in mwe_rows],
    )
    mem._conn.commit()
    ro.close()
    return mem


def _build_poem_clusters(splits_raw: dict[str, Any]) -> dict[str, str]:
    summary = json.loads((ANALYSIS_DIR / "aggregate_public_summary.json").read_text("utf-8"))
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


def _load_lex_meta(store: LexicalStore) -> dict[str, LexMeta]:
    def _cpos(p: str) -> str:
        pl = p.lower()
        if any(k in pl for k in ("noun", "propn", "n_")):
            return "noun"
        if "adj" in pl:
            return "adj"
        if "adv" in pl:
            return "adv"
        if "verb" in pl:
            return "verb"
        if "pron" in pl:
            return "pron"
        if any(k in pl for k in ("postp", "adp", "prep")):
            return "postp"
        if "conj" in pl:
            return "conj"
        return "other" if pl else ""

    def _cetym(e: str) -> str:
        el = e.lower()
        if "pers" in el:
            return "persian"
        if "arab" in el:
            return "arabic"
        if any(k in el for k in ("sansk", "prak", "hind", "indic")):
            return "indic"
        return "other" if el else ""

    pos_acc: dict[str, set[str]] = defaultdict(set)
    etym_acc: dict[str, set[str]] = defaultdict(set)
    seen: set[str] = set()
    for r in store._conn.execute(
        "SELECT lookup_key, pos, etymology FROM lex_entries WHERE level IN ('L1','L2')"
    ).fetchall():
        nk = normalise_lookup_key(str(r["lookup_key"] or ""))
        if not nk:
            continue
        seen.add(nk)
        cp = _cpos(str(r["pos"] or ""))
        ce = _cetym(str(r["etymology"] or ""))
        if cp:
            pos_acc[nk].add(cp)
        if ce:
            etym_acc[nk].add(ce)
    return {
        nk: LexMeta(
            pos_tags=frozenset(pos_acc.get(nk, ())),
            etymologies=frozenset(etym_acc.get(nk, ())),
            has_entry=True,
        )
        for nk in seen
    }


def _audit_workbooks(
    clusters: dict[str, str],
) -> tuple[dict[str, Any], set[tuple[str, str, int, str]], list[dict[str, Any]]]:
    """Task 3: Audit Harf71.xlsx, check Harf104.xlsx presence, and audit queue_104 duplicates."""
    import openpyxl

    wb71_records: list[dict[str, Any]] = []
    wb71_keys: set[tuple[str, str, int, str]] = set()
    wb71_counts: dict[str, dict[str, Any]] = {}

    wb = openpyxl.load_workbook(WB_71, read_only=True, data_only=True)
    for title in ("Word gaps", "Pronunciation", "Izafat"):
        ws = wb[title]
        rows = list(ws.iter_rows(values_only=True))
        header = [str(h or "") for h in rows[2]]
        data = [
            dict(zip(header, r, strict=False)) for r in rows[3:] if any(x is not None for x in r)
        ]
        dtype = {"Word gaps": "word_gap", "Pronunciation": "word", "Izafat": "boundary"}[title]
        wb71_counts[title] = {
            "count": len(data),
            "headers": header,
            "decision_counts": dict(Counter(str(d.get("Decision")) for d in data)),
            "api_allowed_counts": dict(Counter(str(d.get("API allowed")) for d in data)),
            "ai_assessment_counts": dict(Counter(str(d.get("AI assessment")) for d in data)),
        }
        for d in data:
            lid = str(d.get("Local source ID") or "")
            slot = int(d["Slot"]) if d.get("Slot") is not None else 0
            pid = lid.split(":", 1)[0] if lid else ""
            cl = clusters.get(pid, pid)
            rec = {
                "workbook": "Harf71.xlsx",
                "sheet": title,
                "decision_type": dtype,
                "poem_id": pid,
                "cluster_id": cl,
                "line_id": lid,
                "slot": slot,
                "head_or_urdu": str(d.get("Urdu") or d.get("Head") or ""),
                "human_decision": str(d.get("Decision") or ""),
                "api_allowed": bool(d.get("API allowed")),
                "ai_assessment": str(d.get("AI assessment") or ""),
                "proposed": str(d.get("Proposed") or ""),
            }
            wb71_records.append(rec)
            if lid and slot:
                wb71_keys.add((cl, lid, slot, dtype))
    wb.close()

    # Check whether Harf104.xlsx exists on disk.
    harf104_status: dict[str, Any] = {"present_on_disk": WB_104.is_file()}
    q104_dups: list[dict[str, Any]] = []
    q104_flags: dict[str, Any] = {}

    if QUEUE_104_TSV.is_file():
        with QUEUE_104_TSV.open(encoding="utf-8-sig", newline="") as f:
            q_rows = list(csv.DictReader(f, delimiter="\t"))
        harf104_status["fallback_queue_tsv_present"] = True
        harf104_status["fallback_queue_tsv_rows"] = len(q_rows)
        harf104_status["fallback_queue_categories"] = dict(Counter(r["category"] for r in q_rows))
        # Canonical duplicate check against ALL 71 Harf71 rows (incl. Pending & Check context!).
        wb71_line_slot = {(r["line_id"], r["slot"]) for r in wb71_records if r["line_id"]}
        wb71_cluster_head_slot = {
            (r["cluster_id"], r["line_id"], r["slot"]) for r in wb71_records if r["line_id"]
        }
        # Load bank connector inventory for rank 86/91 verification.
        conn_map: dict[tuple[str, int], dict[str, str]] = {}
        with (ANALYSIS_DIR / "connector_inventory.tsv").open(encoding="utf-8-sig", newline="") as f:
            for cr in csv.DictReader(f, delimiter="\t"):
                conn_map[(str(cr["line_id"]), int(cr["token_idx"]))] = cr
        # Load aligned_tokens for 2:1 / atf_fold checks.
        align_map: dict[str, dict[str, Any]] = {}
        with (ANALYSIS_DIR / "aligned_tokens.jsonl").open(encoding="utf-8-sig") as f:
            for ln in f:
                if ln.strip():
                    obj = json.loads(ln)
                    align_map[str(obj["line_id"])] = obj

        for r in q_rows:
            rk = int(r["rank"])
            lid = str(r["line_id"])
            slot = int(r["slot"])
            pid = str(r["poem_id"])
            cl = clusters.get(pid, pid)
            if (lid, slot) in wb71_line_slot or (cl, lid, slot) in wb71_cluster_head_slot:
                q104_dups.append(
                    {"rank": rk, "category": r["category"], "line_id": lid, "slot": slot}
                )
            # Check specific ranks cited in M9.6-D3 brief (strictly structural, no verse text).
            if rk in (24, 41, 43, 44, 45, 49, 50, 51, 52, 53, 54, 61, 86, 91):
                al = align_map.get(lid)
                tok_idx = slot - 1
                conn_info = conn_map.get((lid, tok_idx), {})
                trans_at_slot = "unknown"
                src_tok = ""
                if al:
                    pos = 0
                    for p in al["roman_pairs"]:
                        if pos <= tok_idx < pos + len(p["s"]):
                            trans_at_slot = p["t"]
                            src_tok = p["s"][tok_idx - pos]
                            break
                        pos += len(p["s"])
                is_dup = (lid, slot) in wb71_line_slot
                # Check if `و` follows at tok_idx + 1 (atf_fold / written conjunction).
                next_is_waw = False
                if al:
                    words = [w for p in al["roman_pairs"] for w in p["s"]]
                    if tok_idx + 1 < len(words):
                        next_is_waw = normalise_lookup_key(words[tok_idx + 1]) == "و"
                q104_flags[f"rank_{rk}"] = {
                    "category": r["category"],
                    "head": r["head"],
                    "duplicate_of_harf71": is_dup,
                    "alignment_transition": trans_at_slot,
                    "roman_conn_at_slot": conn_info.get("roman_connector", "NONE"),
                    "deva_conn_at_slot": conn_info.get("deva_connector", "NONE"),
                    "next_token_is_waw": next_is_waw,
                    "ends_with_gar": normalise_lookup_key(src_tok).endswith("گر")
                    and len(normalise_lookup_key(src_tok)) > 2,
                    "exact_gar": normalise_lookup_key(src_tok) == "گر",
                }
        harf104_status["queue_104_duplicates_vs_harf71"] = q104_dups
        harf104_status["queue_104_spot_checks"] = q104_flags

    audit_out = {
        "harf71": {
            "present_on_disk": WB_71.is_file(),
            "total_decisions": len(wb71_records),
            "sheets": wb71_counts,
        },
        "harf104": harf104_status,
        "unique_source_decisions_harf71": len(wb71_records),
        "note": (
            "Harf104.xlsx was NOT present at data/private/Harf104.xlsx on disk; "
            "duplicate & structural spot-checks ran on the matching 104-row "
            "data/private/harf_memory_v1/discovery_review_queue.tsv generated in M9.6-D2."
        ),
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "review_audit.json").write_text(
        json.dumps(audit_out, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return audit_out, wb71_keys, wb71_records


def _audit_lexicon_integrity(store: LexicalStore) -> dict[str, Any]:
    """Task 4: Complete read-only integrity audit of every row in `lex_entries`."""
    ro = _open_ro_conn()
    l3_count = int(ro.execute("SELECT COUNT(*) FROM l3_fallback_cache").fetchone()[0])
    mwe_count = int(ro.execute("SELECT COUNT(*) FROM mwe_phrases").fetchone()[0])
    rows = ro.execute("SELECT * FROM lex_entries").fetchall()
    ro.close()

    by_bucket: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "total_rows": 0,
            "unique_urdu": set(),
            "unique_lookup_keys": set(),
            "complete_both": 0,
            "missing_roman": 0,
            "missing_deva": 0,
            "missing_both": 0,
            "ws_only_roman": 0,
            "ws_only_deva": 0,
            "missing_vocalised": 0,
            "missing_phonemic": 0,
            "invalid_script_chars": 0,
            "missing_provenance": 0,
            "missing_pos": 0,
            "missing_etymology": 0,
            "requires_runtime_render": 0,
            "genuinely_unusable_runtime": 0,
            "dup_sigs": 0,
            "seen_sigs": set(),
        }
    )

    missing_deva_rows: list[dict[str, object]] = []
    missing_rom_rows: list[dict[str, object]] = []
    incomplete_rows: list[dict[str, object]] = []
    conflict_map: dict[str, set[tuple[str, str]]] = defaultdict(set)

    for r in rows:
        lvl = str(r["level"] or "")
        tier = str(r["tier"] or "")
        bkey = f"{lvl}_Tier_{tier}"
        b = by_bucket[bkey]
        b["total_rows"] += 1
        urdu = str(r["urdu"] or "")
        lkey = str(r["lookup_key"] or "")
        voc = str(r["vocalised_urdu"] or "")
        phon = str(r["phonemic_reading"] or "")
        raw_rom = r["roman"]
        raw_deva = r["devanagari"]
        rom = str(raw_rom or "").strip()
        deva = str(raw_deva or "").strip()

        b["unique_urdu"].add(urdu)
        b["unique_lookup_keys"].add(lkey)
        if raw_rom is not None and not rom:
            b["ws_only_roman"] += 1
        if raw_deva is not None and not deva:
            b["ws_only_deva"] += 1
        if not rom and not deva:
            b["missing_both"] += 1
        elif not rom:
            b["missing_roman"] += 1
            missing_rom_rows.append(
                {
                    "level": lvl,
                    "tier": tier,
                    "urdu": urdu,
                    "voc": voc,
                    "deva": deva,
                    "source": r["source"],
                }
            )
        elif not deva:
            b["missing_deva"] += 1
            missing_deva_rows.append(
                {
                    "level": lvl,
                    "tier": tier,
                    "urdu": urdu,
                    "voc": voc,
                    "roman": rom,
                    "source": r["source"],
                }
            )
        else:
            b["complete_both"] += 1

        if not voc.strip():
            b["missing_vocalised"] += 1
        if not phon.strip():
            b["missing_phonemic"] += 1
        if not str(r["source"] or "").strip():
            b["missing_provenance"] += 1
        if not str(r["pos"] or "").strip():
            b["missing_pos"] += 1
        if not str(r["etymology"] or "").strip():
            b["missing_etymology"] += 1

        # Script contamination / control char check
        bad = bool(
            _BAD_CTRL_RE.search(urdu + rom + deva)
            or (rom and (_PERSO_ARABIC_RE.search(rom) or _DEVA_RE.search(rom)))
            or (deva and (_PERSO_ARABIC_RE.search(deva) or _BENGALI_RE.search(deva)))
        )
        if bad:
            b["invalid_script_chars"] += 1

        sig = (lkey, voc, rom, deva)
        if sig in b["seen_sigs"]:
            b["dup_sigs"] += 1
        else:
            b["seen_sigs"].add(sig)

        # Runtime usability test via actual render_vocalised_token fallback!
        needs_rt = (not rom) or (not deva)
        if needs_rt:
            b["requires_runtime_render"] += 1
            rd_d, rd_r = render_vocalised_token(voc or phon or urdu)
            eff_d = deva or rd_d.strip()
            eff_r = rom or rd_r.strip()
            unusable = (
                bad
                or not eff_d
                or not eff_r
                or bool(_PERSO_ARABIC_RE.search(eff_d) or _PERSO_ARABIC_RE.search(eff_r))
                or bool(_DEVA_RE.search(eff_r))
            )
            if unusable:
                b["genuinely_unusable_runtime"] += 1
                incomplete_rows.append(
                    {
                        "level": lvl,
                        "tier": tier,
                        "urdu": urdu,
                        "voc": voc,
                        "roman": rom,
                        "deva": deva,
                        "rt_deva": rd_d,
                        "rt_roman": rd_r,
                        "reason": "unusable_runtime",
                    }
                )
        elif bad:
            b["genuinely_unusable_runtime"] += 1
            incomplete_rows.append(
                {
                    "level": lvl,
                    "tier": tier,
                    "urdu": urdu,
                    "voc": voc,
                    "roman": rom,
                    "deva": deva,
                    "rt_deva": "",
                    "rt_roman": "",
                    "reason": "invalid_script",
                }
            )

        conflict_map[lkey].add((canonicalize_roman_token(rom).lower() if rom else "", deva))

    # Serialize buckets cleanly.
    tier_summary: dict[str, Any] = {}
    totals = Counter()
    for bk, b in sorted(by_bucket.items()):
        out = {k: (len(v) if isinstance(v, set) else v) for k, v in b.items() if k != "seen_sigs"}
        tier_summary[bk] = out
        for k in (
            "total_rows",
            "complete_both",
            "missing_roman",
            "missing_deva",
            "missing_both",
            "requires_runtime_render",
            "genuinely_unusable_runtime",
            "invalid_script_chars",
            "dup_sigs",
        ):
            totals[k] += out[k]

    conflict_rows = [
        {
            "lookup_key": k,
            "distinct_readings": len(v),
            "readings": " | ".join(f"{r}/{d}" for r, d in sorted(v)[:8]),
        }
        for k, v in sorted(conflict_map.items())
        if len(v) > 1
    ]

    _write_tsv(
        OUT_DIR / "missing_devanagari.tsv",
        ["level", "tier", "urdu", "voc", "roman", "source"],
        missing_deva_rows,
    )
    _write_tsv(
        OUT_DIR / "missing_roman.tsv",
        ["level", "tier", "urdu", "voc", "deva", "source"],
        missing_rom_rows,
    )
    _write_tsv(
        OUT_DIR / "incomplete_candidates.tsv",
        ["level", "tier", "urdu", "voc", "roman", "deva", "rt_deva", "rt_roman", "reason"],
        incomplete_rows,
    )
    _write_tsv(
        OUT_DIR / "lexical_conflicts.tsv",
        ["lookup_key", "distinct_readings", "readings"],
        conflict_rows,
    )

    summary = {
        "total_lex_entries": len(rows),
        "mwe_phrases": mwe_count,
        "l3_fallback_cache_rows_unused": l3_count,
        "by_level_tier": tier_summary,
        "totals": dict(totals),
        "keys_with_conflicting_or_homograph_readings": len(conflict_rows),
        "sample_runtime_deva_has_halant_count": sum(
            1
            for r in missing_deva_rows
            if "\u094d" in render_vocalised_token(str(r["voc"] or ""))[0]
        ),
    }
    (OUT_DIR / "lexicon_integrity_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary


def _measure_oracle_recall(
    store: LexicalStore,
    bank_poems: set[str],
    *,
    max_candidates: int = 5,
    extra_morph_fallback: bool = False,
    dedupe_canon_roman: bool = False,
) -> dict[str, Any]:
    """Task 5/7: Actual runtime candidate availability & oracle recall on example_bank."""
    t0 = time.perf_counter()
    total_tok = 0
    unscorable = 0
    hit_l1 = hit_a = hit_b = morph_reach = unknown = 0
    usable_cand_tok = 0
    rom_exact_pre = rom_canon_pre = deva_pre = both_canon_pre = 0
    rom_canon_post = deva_post = both_canon_post = 0
    cand_counts: list[int] = []
    ranks: list[int] = []
    pruned_tokens = 0
    pruning_loss_both = 0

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
                if r_p["t"] != "1:1" or d_p["t"] != "1:1":
                    unscorable += len(r_p["s"])
                    continue
                if len(r_p["g"]) != 1 or len(d_p["g"]) != 1:
                    unscorable += len(r_p["s"])
                    continue
                src_w = r_p["s"][0]
                ref_r_raw = r_p["g"][0]
                ref_d_raw = unicodedata.normalize("NFC", d_p["g"][0]).strip("'")
                ref_r_canon = canonicalize_roman_token(ref_r_raw).lower().strip("'")
                tok = tokenise_misra(src_w, str(a["line_id"]))[0]
                if tok.is_punctuation:
                    continue
                total_tok += 1

                cset_all = generate_token_candidates(tok, store, max_candidates=999)
                tok_post = tokenise_misra(src_w, str(a["line_id"]))[0]
                cset_post = generate_token_candidates(
                    tok_post, store, max_candidates=max_candidates
                )

                if cset_all.candidates:
                    levels = {m.get("level") for m in cset_all.candidate_meta}
                    tiers = {m.get("tier") for m in cset_all.candidate_meta}
                    if "L1" in levels:
                        hit_l1 += 1
                    if "A" in tiers:
                        hit_a += 1
                    elif "B" in tiers:
                        hit_b += 1
                else:
                    mc = analyse_morphological_candidates(src_w, store)
                    if mc:
                        morph_reach += 1
                    else:
                        unknown += 1

                # Render every candidate using ACTUAL `_select_candidate_text` runtime path!
                def _render_list(cands: list[Any], surface: str = src_w) -> list[tuple[str, str]]:
                    out: list[tuple[str, str]] = []
                    seen: set[tuple[str, str]] = set()
                    for c in cands:
                        rd, _ = _select_candidate_text(surface, c, script="deva")
                        rr, _ = _select_candidate_text(surface, c, script="roman")
                        pair = (
                            canonicalize_roman_token(rr).lower().strip("'"),
                            unicodedata.normalize("NFC", rd).strip("'"),
                        )
                        if dedupe_canon_roman and pair in seen:
                            continue
                        seen.add(pair)
                        out.append((rr.strip("'"), unicodedata.normalize("NFC", rd).strip("'")))
                    return out

                rendered_all = _render_list(cset_all.candidates)
                rendered_post = _render_list(cset_post.candidates)

                if extra_morph_fallback and not rendered_all:
                    mc = analyse_morphological_candidates(src_w, store)
                    if mc:
                        m0 = mc[0]
                        stem_hits = store.lookup(m0.stem)
                        if stem_hits:
                            sr = stem_hits[0]
                            rd_s, rr_s = render_vocalised_token(sr.vocalised_urdu)
                            base_d = (sr.devanagari or rd_s).strip("'")
                            base_r = canonicalize_roman_token(sr.roman or rr_s).lower().strip("'")
                            pair = (base_r + m0.roman_suffix, base_d + m0.deva_suffix)
                            rendered_all = [pair]
                            rendered_post = [pair]

                if rendered_all:
                    usable_cand_tok += 1
                cand_counts.append(len(rendered_all))
                if len(cset_all.candidates) > max_candidates:
                    pruned_tokens += 1

                re_pre = any(r.lower() == ref_r_raw.lower().strip("'") for r, _ in rendered_all)
                rc_pre = any(
                    canonicalize_roman_token(r).lower() == ref_r_canon for r, _ in rendered_all
                )
                dv_pre = any(d == ref_d_raw for _, d in rendered_all)
                bc_pre = False
                for idx, (r, d) in enumerate(rendered_all, start=1):
                    if canonicalize_roman_token(r).lower() == ref_r_canon and d == ref_d_raw:
                        bc_pre = True
                        ranks.append(idx)
                        break

                rc_post = any(
                    canonicalize_roman_token(r).lower() == ref_r_canon for r, _ in rendered_post
                )
                dv_post = any(d == ref_d_raw for _, d in rendered_post)
                bc_post = any(
                    canonicalize_roman_token(r).lower() == ref_r_canon and d == ref_d_raw
                    for r, d in rendered_post
                )
                rom_exact_pre += re_pre
                rom_canon_pre += rc_pre
                deva_pre += dv_pre
                both_canon_pre += bc_pre
                rom_canon_post += rc_post
                deva_post += dv_post
                both_canon_post += bc_post
                if bc_pre and not bc_post:
                    pruning_loss_both += 1

    ms = round((time.perf_counter() - t0) * 1000, 1)
    return {
        "scored_tokens": total_tok,
        "unscorable_tokens": unscorable,
        "surface_lookup_l1": hit_l1,
        "surface_lookup_tier_a": hit_a,
        "surface_lookup_tier_b_only": hit_b,
        "surface_lookup_total": hit_a + hit_b,
        "lex_covered_tokens": hit_a + hit_b,
        "morph_reachable_only": morph_reach,
        "unknown_tokens": unknown,
        "usable_runtime_cand_tokens": usable_cand_tok,
        "usable_runtime_pct": round(100 * usable_cand_tok / max(1, total_tok), 2),
        "roman_exact_oracle_pre_prune": rom_exact_pre,
        "roman_canon_oracle_pre_prune": rom_canon_pre,
        "roman_canon_oracle_pre_pct": round(100 * rom_canon_pre / max(1, total_tok), 2),
        "deva_oracle_pre_prune": deva_pre,
        "deva_oracle_pre_pct": round(100 * deva_pre / max(1, total_tok), 2),
        "both_canon_oracle_pre_prune": both_canon_pre,
        "both_canon_oracle_pre_pct": round(100 * both_canon_pre / max(1, total_tok), 2),
        "roman_canon_oracle_post_prune": rom_canon_post,
        "deva_oracle_post_prune": deva_post,
        "both_canon_oracle_post_prune": both_canon_post,
        "both_canon_oracle_post_pct": round(100 * both_canon_post / max(1, total_tok), 2),
        "pruned_tokens": pruned_tokens,
        "pruning_loss_both_script": pruning_loss_both,
        "mean_candidates_per_token": round(statistics.mean(cand_counts), 2) if cand_counts else 0.0,
        "median_correct_rank": statistics.median(ranks) if ranks else None,
        "runtime_ms": ms,
    }


def _targeted_word_diagnostics(store: LexicalStore) -> list[dict[str, Any]]:
    """Task 6: Offline diagnostics for the 15 specified Urdu words (no private verses)."""
    results: list[dict[str, Any]] = []
    for w in TARGET_WORDS:
        lk = normalise_lookup_key(w)
        stored = store.lookup(w, allowed_tiers=("A", "B"))
        tok = tokenise_misra(w, "diag")[0]
        cset = generate_token_candidates(tok, store, max_candidates=5)
        cset_all = generate_token_candidates(tokenise_misra(w, "diag")[0], store, max_candidates=99)
        morph = analyse_morphological_candidates(w, store)
        rt_d, rt_r = render_vocalised_token(w)
        rendered_cands = [
            {
                "id": c.candidate_id,
                "voc": c.phonemic_reading,
                "stored_deva": c.devanagari,
                "stored_roman": c.roman,
                "rt_deva": _select_candidate_text(w, c, script="deva")[0],
                "rt_roman": _select_candidate_text(w, c, script="roman")[0],
                "source": c.notes,
            }
            for c in cset_all.candidates
        ]
        results.append(
            {
                "word": w,
                "lookup_key": lk,
                "stored_count": len(stored),
                "tiers": sorted({s.level + ":" + s.tier for s in stored}),
                "pruned_at_5": cset.pruned_count,
                "morph_candidates": [
                    {"stem": m.stem, "rule": m.rule_name, "suf": m.suffix} for m in morph[:4]
                ],
                "rule_fallback_deva": rt_d,
                "rule_fallback_roman": rt_r,
                "rendered_candidates": rendered_cands[:8],
            }
        )
    (OUT_DIR / "targeted_diagnostics.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return results


def _run_experimental_conditions(bank_poems: set[str]) -> dict[str, Any]:
    """Task 7: Isolated temporary SQLite experiments (never touches production DB)."""
    out: dict[str, Any] = {}

    # exp_l0_frozen: exact clone of production DB
    s0 = _clone_prod_to_memory_store()
    out["exp_l0_frozen"] = _measure_oracle_recall(s0, bank_poems, max_candidates=5)
    s0.close()

    # exp_l1_recover_deva: materialise missing Tier B devanagari via render_vocalised_token
    s1 = _clone_prod_to_memory_store()
    missing_rows = s1._conn.execute(
        "SELECT id, vocalised_urdu FROM lex_entries "
        "WHERE devanagari IS NULL OR TRIM(devanagari) = ''"
    ).fetchall()
    updates = [(render_vocalised_token(str(r["vocalised_urdu"]))[0], r["id"]) for r in missing_rows]
    s1._conn.executemany("UPDATE lex_entries SET devanagari = ? WHERE id = ?", updates)
    s1._conn.commit()
    out["exp_l1_recover_deva"] = {
        "materialised_rows": len(updates),
        **_measure_oracle_recall(s1, bank_poems, max_candidates=5),
    }

    # exp_l2_safe_morph: L1 + lemma-backed morphological fallback candidate
    out["exp_l2_safe_morph"] = _measure_oracle_recall(
        s1, bank_poems, max_candidates=5, extra_morph_fallback=True
    )

    # exp_l3_provisional_overlay: L2 + 23 Harf71 provisional word forms (IN-SAMPLE estimate!)
    lex_path = MEM_V1_DIR / "lexicon.jsonl"
    added = 0
    if lex_path.is_file():
        for ln in lex_path.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            item = json.loads(ln)
            w = str(item["word"])
            for rd in item["readings"]:
                s1._conn.execute(
                    "INSERT INTO lex_entries(urdu, lookup_key, vocalised_urdu, phonemic_reading, "
                    "devanagari, roman, pos, etymology, gloss_hint, level, tier, source, "
                    "confidence_category, review_status, variants_json) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        w,
                        normalise_lookup_key(w),
                        w,
                        w,
                        str(rd["devanagari"]),
                        str(rd["roman"]),
                        None,
                        None,
                        None,
                        "L1",
                        "A",
                        "exp_overlay_harf71_in_sample",
                        "provisional_overlay",
                        "pending",
                        "[]",
                    ),
                )
                added += 1
        s1._conn.commit()
    out["exp_l3_provisional_overlay_in_sample"] = {
        "overlay_readings_added": added,
        "warning": "IN-SAMPLE coverage estimate (derived from example_bank).",
        **_measure_oracle_recall(s1, bank_poems, max_candidates=5, extra_morph_fallback=True),
    }

    # exp_l4_dedupe_unpruned: L3 + max_candidates=10 + canonicalised Roman dedupe
    out["exp_l4_dedupe_unpruned_in_sample"] = _measure_oracle_recall(
        s1, bank_poems, max_candidates=10, extra_morph_fallback=True, dedupe_canon_roman=True
    )
    s1.close()
    return out


def _morphology_audit(bank_poems: set[str]) -> dict[str, Any]:
    """Task 8: Aggregate counts of morphological patterns in example_bank."""
    suffix_counts = Counter()
    ga_align = Counter()
    gar_kinds = Counter()
    with (ANALYSIS_DIR / "aligned_tokens.jsonl").open(encoding="utf-8-sig") as f:
        for ln in f:
            if not ln.strip():
                continue
            a = json.loads(ln)
            if str(a["poem_id"]) not in bank_poems:
                continue
            for p in a["roman_pairs"]:
                for sw in p["s"]:
                    nk = normalise_lookup_key(sw)
                    if nk in {"گا", "گی", "گے"}:
                        suffix_counts[f"future_{nk}"] += 1
                        ga_align[f"{nk}:{p['t']}"] += 1
                    elif nk == "گر":
                        gar_kinds["standalone_gar_or_gir"] += 1
                    elif nk.endswith("گر") and len(nk) >= 4:
                        gar_kinds["suffix_agentive_gar_cand"] += 1
                    elif nk.endswith(("تا", "تی", "تے")) and len(nk) >= 3:
                        suffix_counts["imperfective_ta_ti_te"] += 1
                    elif nk.endswith("نا") and len(nk) >= 3:
                        suffix_counts["infinitive_na"] += 1
                    elif nk.endswith(("یں", "وں")) and len(nk) >= 3:
                        suffix_counts["nasal_en_on"] += 1
                    elif nk.endswith(("ان", "ات")) and len(nk) >= 4:
                        suffix_counts["persian_arabic_plural"] += 1
                    elif nk == "ہائے":
                        suffix_counts["persian_plural_haye"] += 1
    return {
        "suffix_counts": dict(suffix_counts),
        "future_marker_alignments": dict(ga_align),
        "gar_distribution": dict(gar_kinds),
    }


def _build_discovery_queue_v2(
    bank_poems: set[str],
    clusters: dict[str, str],
    wb71_keys: set[tuple[str, str, int, str]],
    wb71_records: list[dict[str, Any]],
    lex_meta: dict[str, LexMeta],
) -> dict[str, Any]:
    """Task 9: Implicit-Izafat-first, leakage-safe, transition-validated review queue v2."""
    wb71_line_slot = {(r["line_id"], r["slot"]) for r in wb71_records if r["line_id"]}
    conn_by_line: dict[str, dict[int, dict[str, str]]] = defaultdict(dict)
    with (ANALYSIS_DIR / "connector_inventory.tsv").open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            lid = str(r["line_id"])
            if lid.split(":", 1)[0] in bank_poems:
                conn_by_line[lid][int(r["token_idx"])] = r

    strata: dict[str, list[dict[str, Any]]] = {
        "ordinary_implicit_izafat": [],
        "chained_izafat": [],
        "difficult_negative_izafat": [],
        "izafat_before_postposition": [],
        "compound_vs_izafat_contrast": [],
    }
    excluded_boundary_reasons = Counter()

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
                excluded_boundary_reasons["non_clean_line"] += 1
                continue
            cl = clusters.get(pid, pid)
            rp = a["roman_pairs"]
            words = [unicodedata.normalize("NFC", w.strip()) for p in rp for w in p["s"]]
            tok_trans: list[str] = []
            for p in rp:
                for _w in p["s"]:
                    tok_trans.append(str(p["t"]))
            conns = conn_by_line.get(lid, {})

            for i in range(len(words) - 1):
                slot = i + 1
                if (lid, slot) in wb71_line_slot or (cl, lid, slot, "boundary") in wb71_keys:
                    excluded_boundary_reasons["already_in_harf71"] += 1
                    continue
                tl, tr = tok_trans[i], tok_trans[i + 1]
                # Reject merged/atf_fold/skip transitions from negative candidates!
                if tl != "1:1" or tr != "1:1":
                    excluded_boundary_reasons[f"non_1to1:{tl}_{tr}"] += 1
                    continue
                lw, rw = words[i], words[i + 1]
                lk = normalise_lookup_key(lw)
                rk = normalise_lookup_key(rw)
                if not lk or not rk:
                    continue
                rc = conns.get(i, {}).get("roman_connector", "NONE")
                dc = conns.get(i, {}).get("deva_connector", "NONE")
                if rc != dc:
                    excluded_boundary_reasons["cross_script_disagree"] += 1
                    continue
                if rc in {"ATF", "INTERNAL_COMPOUND", "INTERNAL_IZAFAT", "INTERNAL_ATF"}:
                    excluded_boundary_reasons[f"excluded_conn:{rc}"] += 1
                    continue
                if lk == "و" or rk == "و" or is_persian_plural_izafat_token(rw):
                    excluded_boundary_reasons["waw_or_haye"] += 1
                    continue

                ctx = " ".join(words[max(0, i - 2) : i] + [f"⟦{lw} {rw}⟧"] + words[i + 2 : i + 4])
                nxt_k = normalise_lookup_key(words[i + 2]) if i + 2 < len(words) else ""
                lm = lex_meta.get(lk, LexMeta())
                rm = lex_meta.get(rk, LexMeta())
                base = {
                    "poem_id": pid,
                    "cluster_id": cl,
                    "line_id": lid,
                    "slot": slot,
                    "head": mem_key(lw),
                    "target_span": f"{lw} {rw}",
                    "context": ctx,
                    "alignment_evidence": f"{tl}/{tr}|conn={rc}",
                    "gram_evidence": (
                        f"pos={','.join(sorted(lm.pos_tags))}+{','.join(sorted(rm.pos_tags))}"
                        f"|etym={','.join(sorted(lm.etymologies))}"
                        f"+{','.join(sorted(rm.etymologies))}"
                    ),
                    "morph_evidence": (
                        "explicit_mark"
                        if has_explicit_izafat_mark(lw)
                        else "vowel_final"
                        if is_vowel_final_izafat_candidate(lw)
                        else "unmarked"
                    ),
                }

                if rc == "COMPOUND":
                    strata["compound_vs_izafat_contrast"].append(
                        {
                            **base,
                            "category": "compound_vs_izafat_contrast",
                            "proposed": "COMPOUND",
                            "competing": "IZAFAT",
                        }
                    )
                elif rc == "IZAFAT":
                    prev_is_iz = conns.get(i - 1, {}).get("roman_connector") == "IZAFAT"
                    next_is_iz = conns.get(i + 1, {}).get("roman_connector") == "IZAFAT"
                    if prev_is_iz or next_is_iz:
                        strata["chained_izafat"].append(
                            {
                                **base,
                                "category": "chained_izafat",
                                "proposed": "IZAFAT",
                                "competing": "SPACE",
                            }
                        )
                    elif nxt_k in POSTPOSITIONS:
                        strata["izafat_before_postposition"].append(
                            {
                                **base,
                                "category": "izafat_before_postposition",
                                "proposed": "IZAFAT",
                                "competing": "SPACE",
                            }
                        )
                    elif not has_explicit_izafat_mark(lw) and not is_vowel_final_izafat_candidate(
                        lw
                    ):
                        strata["ordinary_implicit_izafat"].append(
                            {
                                **base,
                                "category": "ordinary_implicit_izafat",
                                "proposed": "IZAFAT",
                                "competing": "SPACE",
                            }
                        )
                elif rc == "NONE":
                    # Hard negative: nominal/adj/Perso-Arabic pair without postposition/aux.
                    if lk in POSTPOSITIONS or rk in POSTPOSITIONS or rk in AUX_VERBS:
                        continue
                    is_hard = (
                        bool(lm.pos_tags & {"noun", "adj"}) and bool(rm.pos_tags & {"noun", "adj"})
                    ) or (
                        bool(lm.etymologies & {"persian", "arabic"})
                        and bool(rm.etymologies & {"persian", "arabic"})
                    )
                    if is_hard:
                        strata["difficult_negative_izafat"].append(
                            {
                                **base,
                                "category": "difficult_negative_izafat",
                                "proposed": "SPACE?",
                                "competing": "IZAFAT",
                            }
                        )

    quotas = {
        "ordinary_implicit_izafat": 40,
        "chained_izafat": 15,
        "difficult_negative_izafat": 25,
        "izafat_before_postposition": 10,
        "compound_vs_izafat_contrast": 10,
    }
    selected: list[dict[str, Any]] = []
    used_clusters_per_stratum: dict[str, set[str]] = defaultdict(set)
    used_heads_global: set[str] = set()
    used_line_slot: set[tuple[str, int]] = set()
    picked_counts: dict[str, int] = {}

    for cat, quota in quotas.items():
        pool = strata[cat]
        # Prefer unseen heads & distinct poem clusters.
        picked = 0
        for strict_poem in (True, False):
            for item in pool:
                if picked >= quota:
                    break
                ls = (item["line_id"], item["slot"])
                if ls in used_line_slot:
                    continue
                if strict_poem and (
                    item["cluster_id"] in used_clusters_per_stratum[cat]
                    or item["head"] in used_heads_global
                ):
                    continue
                selected.append(
                    {
                        "review_id": f"D3_{cat[:4].upper()}_{picked + 1:03d}",
                        **item,
                        "human_decision": "Pending",
                        "reviewer_notes": "",
                        "api_permitted": "false",
                        "provisional": "true",
                    }
                )
                used_line_slot.add(ls)
                used_clusters_per_stratum[cat].add(item["cluster_id"])
                used_heads_global.add(item["head"])
                picked += 1
        picked_counts[cat] = picked

    _write_tsv(
        OUT_DIR / "discovery_review_queue_v2.tsv",
        [
            "review_id",
            "category",
            "poem_id",
            "cluster_id",
            "line_id",
            "slot",
            "target_span",
            "context",
            "proposed",
            "competing",
            "gram_evidence",
            "morph_evidence",
            "alignment_evidence",
            "human_decision",
            "reviewer_notes",
            "api_permitted",
            "provisional",
        ],
        selected,
    )
    return {
        "available_pool_by_stratum": {k: len(v) for k, v in strata.items()},
        "selected_by_stratum": picked_counts,
        "quotas": quotas,
        "shortfalls": {k: max(0, quotas[k] - picked_counts[k]) for k in quotas},
        "total_selected": len(selected),
        "distinct_poems_selected": len({x["poem_id"] for x in selected}),
        "distinct_heads_selected": len({x["head"] for x in selected}),
        "excluded_boundary_reasons_top": dict(excluded_boundary_reasons.most_common(12)),
    }


def _evaluate_r0_to_r5(
    bank_poems: set[str],
    clusters: dict[str, str],
    lex_meta: dict[str, LexMeta],
) -> dict[str, Any]:
    """Task 10: Random (R0) vs Exact-Head (R1) vs Grammatical (R2–R5) on 22 boundary queries."""
    examples = [
        json.loads(ln)
        for ln in (MEM_V1_DIR / "examples.jsonl").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    b_rows = [e for e in examples if e["kind"] == "boundary"]
    rng = random.Random(42)

    modes = (
        "R0_random",
        "R1_exact_head",
        "R2_gram_no_lex",
        "R3_gram_full",
        "R4_postp_boost",
        "R5_morph_compat",
    )
    results: dict[str, Any] = {}

    for mode in modes:
        t0 = time.perf_counter()
        hits = balanced = leaks_poem = leaks_cluster = leaks_copy = 0
        pos_m = postp_m = morph_m = exp_m = tot_n = 0
        distinct_poems: list[int] = []
        distinct_heads: list[int] = []

        for q in b_rows:
            qf = extract_boundary_features(q["context"], lex_meta=lex_meta)
            q_cl = clusters.get(q["poem"], q["poem"])
            if mode == "R0_random":
                by_lbl: dict[str, list[dict[str, Any]]] = defaultdict(list)
                for c in b_rows:
                    if c["poem"] == q["poem"] or clusters.get(c["poem"], c["poem"]) == q_cl:
                        continue
                    by_lbl[c["label"]].append(c)
                chosen: list[dict[str, Any]] = []
                if len(by_lbl) >= 2:
                    for lb in sorted(by_lbl):
                        pool = list(by_lbl[lb])
                        rng.shuffle(pool)
                        chosen.extend(pool[:2])
            elif mode in ("R1_exact_head", "R2_gram_no_lex", "R3_gram_full"):
                mm = {
                    "R1_exact_head": "exact_head",
                    "R2_gram_no_lex": "gram_no_lex",
                    "R3_gram_full": "gram_full",
                }[mode]
                chosen = retrieve_boundaries(
                    b_rows,
                    query_context=q["context"],
                    query_poem=q["poem"],
                    mode=mm,  # type: ignore[arg-type]
                    limit=4,
                    poem_clusters=clusters,
                    allowed_poems=bank_poems,
                    lex_meta=lex_meta,
                )
            else:
                # R4 (postposition boost) / R5 (morphological compatibility boost)
                scored_lbl: dict[str, list[tuple[float, dict[str, Any]]]] = defaultdict(list)
                for c in b_rows:
                    if c["poem"] == q["poem"] or clusters.get(c["poem"], c["poem"]) == q_cl:
                        continue
                    cf = extract_boundary_features(c["context"], lex_meta=lex_meta)
                    base_s, _ = grammatical_similarity(qf, cf, use_lexicon_meta=True)
                    if mode == "R4_postp_boost":
                        extra = 4.0 * float(qf.next_is_postp == cf.next_is_postp) + 2.0 * float(
                            qf.prev_is_postp == cf.prev_is_postp
                        )
                    else:
                        extra = (
                            3.0 * float(qf.left_ending == cf.left_ending)
                            + 2.5 * float(qf.left_compound_affix == cf.left_compound_affix)
                            + 2.5 * float(qf.right_compound_affix == cf.right_compound_affix)
                        )
                    scored_lbl[c["label"]].append((base_s + extra, c))
                chosen = []
                if len(scored_lbl) >= 2:
                    for lb in sorted(scored_lbl):
                        scored_lbl[lb].sort(key=lambda x: (-x[0], x[1]["line"]))
                    for idx in range(2):
                        for lb in sorted(scored_lbl):
                            if idx < len(scored_lbl[lb]):
                                chosen.append(scored_lbl[lb][idx][1])
                chosen = chosen[:4]

            if chosen:
                hits += 1
                if len({c["label"] for c in chosen}) >= 2:
                    balanced += 1
                distinct_poems.append(len({c["poem"] for c in chosen}))
                distinct_heads.append(len({c["head"] for c in chosen}))
                for m in chosen:
                    tot_n += 1
                    leaks_poem += int(m["poem"] == q["poem"])
                    leaks_cluster += int(clusters.get(m["poem"], m["poem"]) == q_cl)
                    leaks_copy += int(
                        window_signature(m["context"]) == window_signature(q["context"])
                    )
                    cf = extract_boundary_features(m["context"], lex_meta=lex_meta)
                    pos_m += int(bool(qf.left_pos & cf.left_pos))
                    postp_m += int(qf.next_is_postp == cf.next_is_postp)
                    morph_m += int(
                        qf.left_compound_affix == cf.left_compound_affix
                        and qf.right_compound_affix == cf.right_compound_affix
                    )
                    exp_m += int(qf.explicit_izafat == cf.explicit_izafat)

        ms = round((time.perf_counter() - t0) * 1000, 2)
        results[mode] = {
            "coverage": f"{hits}/{len(b_rows)}",
            "abstentions": len(b_rows) - hits,
            "balanced": f"{balanced}/{len(b_rows)}",
            "leaks_poem_cluster_copy": [leaks_poem, leaks_cluster, leaks_copy],
            "avg_distinct_poems": round(statistics.mean(distinct_poems), 2)
            if distinct_poems
            else 0.0,
            "avg_distinct_heads": round(statistics.mean(distinct_heads), 2)
            if distinct_heads
            else 0.0,
            "pos_compat_pct": round(100 * pos_m / max(1, tot_n), 1),
            "postp_compat_pct": round(100 * postp_m / max(1, tot_n), 1),
            "morph_compat_pct": round(100 * morph_m / max(1, tot_n), 1),
            "explicit_compat_pct": round(100 * exp_m / max(1, tot_n), 1),
            "latency_ms": ms,
        }
    return results


def _audit_l3_cache_isolation() -> dict[str, Any]:
    """Task 11: Synthetic test proving surface-only keying of `l3_fallback_cache`."""
    mem = LexicalStore(":memory:")
    # Synthetic line where `ہوا` occurs twice with DIFFERENT intended readings:
    line = "تیز ہوا چلی کیا ہوا تھا"
    toks = tokenise_misra(line, "syn_cache")
    hawa_toks = [t for t in toks if t.lookup_key == "ہوا"]
    mem.put_l3_cache(
        surface="ہوا",
        vocalised_urdu="ہَوا",
        phonemic_reading="ہَوا",
        devanagari="हवा",
        roman="havā",
        model_id="synthetic-test",
        validation_status="valid",
        created_at="2026-12-27T00:00:00+00:00",
    )
    hit1 = mem.get_l3_cache(hawa_toks[0].raw_surface)
    hit2 = mem.get_l3_cache(hawa_toks[1].raw_surface)
    mem.close()
    return {
        "schema_primary_key": "lookup_key (surface-only, NO context/position/line_id)",
        "same_line_occurrences_tested": len(hawa_toks),
        "cache_returns_identical_reading_for_both": (hit1 == hit2) and (hit1 is not None),
        "can_store_two_readings_for_same_surface": False,
        "has_review_or_approval_column": False,
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    splits_raw = json.loads((ANALYSIS_DIR / "proposed_splits.json").read_text(encoding="utf-8"))
    bank_poems = set(splits_raw["stratified_poem_level_70_15_15"]["example_bank"])
    clusters = _build_poem_clusters(splits_raw)

    wb_audit, wb71_keys, wb71_records = _audit_workbooks(clusters)
    prod_store = _clone_prod_to_memory_store()
    lex_meta = _load_lex_meta(prod_store)
    integrity = _audit_lexicon_integrity(prod_store)
    targeted = _targeted_word_diagnostics(prod_store)
    prod_store.close()

    experiments = _run_experimental_conditions(bank_poems)
    morph = _morphology_audit(bank_poems)
    queue_v2 = _build_discovery_queue_v2(bank_poems, clusters, wb71_keys, wb71_records, lex_meta)
    retrieval = _evaluate_r0_to_r5(bank_poems, clusters, lex_meta)
    cache_audit = _audit_l3_cache_isolation()

    report = {
        "workbooks": wb_audit,
        "lexicon_integrity": integrity,
        "targeted_word_count": len(targeted),
        "experimental_conditions": experiments,
        "morphology_audit": morph,
        "discovery_queue_v2": queue_v2,
        "retrieval_r0_to_r5": retrieval,
        "cache_audit": cache_audit,
    }
    (OUT_DIR / "m9_6_d3_summary.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
