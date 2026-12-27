"""Harf M9.6-D1 — Offline three-script Rekhta corpus audit & alignment runner.

STRICTLY OFFLINE (₹0.00 API spend) & READ-ONLY:
  - Reads ONLY `data/private/rekhta_review/`.
  - Never scans any other private directory or touches `scan_04.png`.
  - Opens `local_cache/lexicon.sqlite3` in read-only URI mode (`?mode=ro`)
    and NEVER queries `l3_fallback_cache`.
  - Never modifies source files, review_status, api_permitted, or split fields.
  - Writes ALL private derived reports under gitignored `data/private/rekhta_analysis/`.
  - Prints ONLY aggregate non-reconstructive statistics to stdout.
"""

from __future__ import annotations

import csv
import json
import random
import re
import sqlite3
import statistics
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from evaluation.corpus_alignment import (  # noqa: E402
    align_three_scripts,
    tokenize_target_script,
)

from app.linguistics.morphology import analyse_morphological_candidates  # noqa: E402
from app.linguistics.roman_normalizer import canonicalize_roman_token  # noqa: E402
from app.linguistics.unicode_utils import (  # noqa: E402
    TAKHALLUS_MARK,
    has_explicit_izafat_mark,
    is_persian_plural_izafat_token,
    is_vowel_final_izafat_candidate,
    normalise_lookup_key,
    tokenise_misra,
)

CORPUS_DIR = PROJECT_ROOT / "data" / "private" / "rekhta_review"
OUT_DIR = PROJECT_ROOT / "data" / "private" / "rekhta_analysis"
REVIEW_DIR = OUT_DIR / "review"
LEXICON_DB = PROJECT_ROOT / "local_cache" / "lexicon.sqlite3"

_PERSO_ARABIC_RE = re.compile(
    r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]"
)
_DEVA_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_RE = re.compile(r"[A-Za-z\u00C0-\u024F\u1E00-\u1EFF]")
_BENGALI_RE = re.compile(r"[\u0980-\u09FF]")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\ufeff]")
_POSTPOSITIONS = frozenset({"کا", "کی", "کے", "کو", "میں", "سے", "پر", "نے", "تک", "پہ", "بھی"})
_URL_RE = re.compile(r"^https://(?:www\.)?rekhta\.org/ghazals/[a-zA-Z0-9][a-zA-Z0-9_-]{0,210}/?$")
_HOMOGRAPH_PROBES = ("ہوا", "میں", "علم", "کھلے", "کہیں", "مرے", "تری", "اسے", "اور")


def _infer_poet_slug(raw_slug: str, poem_id: str) -> str:
    """Audit-only poet slug helper when raw JSONL poet_slug is blank (never mutates sources)."""
    cleaned = str(raw_slug or "").strip()
    if cleaned:
        return cleaned
    for known in ("irfan-siddiqi", "shakeb-jalali", "ahmad-mushtaq"):
        if f"-{known}-" in poem_id or poem_id.endswith(f"-{known}"):
            return known
    return "unknown"


class ReadOnlyLexicon:
    """Strictly read-only view of `lex_entries` (NEVER touches `l3_fallback_cache`)."""

    def __init__(self, db_path: Path) -> None:
        uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
        self._conn = sqlite3.connect(uri, uri=True)
        self._by_key: dict[str, list[dict[str, str]]] = defaultdict(list)
        self._rom_lookup: dict[str, set[str]] = defaultdict(set)
        self._deva_lookup: dict[str, set[str]] = defaultdict(set)
        self._load()

    def _load(self) -> None:
        cur = self._conn.execute(
            "SELECT lookup_key, level, tier, roman, devanagari, pos, etymology "
            "FROM lex_entries WHERE level IN ('L1', 'L2')"
        )
        for key, level, tier, rom, deva, pos, etym in cur.fetchall():
            k = normalise_lookup_key(str(key or ""))
            if not k:
                continue
            self._by_key[k].append(
                {
                    "level": str(level or ""),
                    "tier": str(tier or ""),
                    "roman": str(rom or ""),
                    "devanagari": str(deva or ""),
                    "pos": str(pos or ""),
                    "etymology": str(etym or ""),
                }
            )
            if rom:
                self._rom_lookup[k].add(canonicalize_roman_token(str(rom)).lower().strip("'"))
            if deva:
                self._deva_lookup[k].add(unicodedata.normalize("NFC", str(deva)).strip("'"))

    def lookup(self, surface: str) -> list[dict[str, str]]:
        return self._by_key.get(normalise_lookup_key(surface), [])

    def has_lemma(self, stem: str) -> bool:
        return normalise_lookup_key(stem) in self._by_key

    @property
    def rom_lookup(self) -> dict[str, set[str]]:
        return self._rom_lookup

    @property
    def deva_lookup(self) -> dict[str, set[str]]:
        return self._deva_lookup

    def close(self) -> None:
        self._conn.close()


def _safe_tsv_cell(val: object) -> str:
    s = str(val if val is not None else "")
    return f"'{s}" if s.startswith(("=", "+", "-", "@")) else s


def _write_tsv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: _safe_tsv_cell(r.get(k, "")) for k in fieldnames})


def _load_corpus() -> tuple[
    list[dict[str, object]], list[dict[str, object]], list[dict[str, object]]
]:
    poems: list[dict[str, object]] = []
    lines: list[dict[str, object]] = []
    issues: list[dict[str, object]] = []

    poem_dirs = sorted(d for d in CORPUS_DIR.iterdir() if d.is_dir())
    for pdir in poem_dirs:
        jl = pdir / "lines.jsonl"
        tsv = pdir / "review.tsv"
        mf = pdir / "manifest.json"
        if not (jl.is_file() and tsv.is_file() and mf.is_file()):
            issues.append({"poem_id": pdir.name, "issue": "missing_bundle_file"})
            continue

        manifest = json.loads(mf.read_text(encoding="utf-8"))
        j_rows = [
            json.loads(ln) for ln in jl.read_text(encoding="utf-8").splitlines() if ln.strip()
        ]
        with tsv.open("r", encoding="utf-8-sig", newline="") as f:
            t_rows = list(csv.DictReader(f, delimiter="\t"))

        if len(j_rows) != manifest.get("lines"):
            issues.append({"poem_id": pdir.name, "issue": "jsonl_manifest_line_mismatch"})
        if len(j_rows) != len(t_rows):
            issues.append({"poem_id": pdir.name, "issue": "jsonl_tsv_row_mismatch"})
        if len(j_rows) % 2 != 0:
            issues.append({"poem_id": pdir.name, "issue": "odd_line_count"})

        # Verify manifest URLs structurally offline.
        for lang, src_meta in (manifest.get("sources") or {}).items():
            url = str(src_meta.get("url") or "")
            parsed = urlsplit(url)
            if parsed.scheme != "https" or parsed.netloc not in {"rekhta.org", "www.rekhta.org"}:
                issues.append({"poem_id": pdir.name, "issue": f"bad_url_{lang}"})

        raw_poet_slug = str(j_rows[0].get("poet_slug") or "") if j_rows else ""
        poet_slug = _infer_poet_slug(raw_poet_slug, pdir.name)
        poems.append(
            {
                "poem_id": pdir.name,
                "raw_poet_slug": raw_poet_slug,
                "poet_slug": poet_slug,
                "lines_count": len(j_rows),
                "couplets_count": len(j_rows) // 2,
                "rows": j_rows,
            }
        )
        lines.extend(j_rows)
    return poems, lines, issues


def _structural_audit(
    poems: list[dict[str, object]],
    lines: list[dict[str, object]],
    bundle_issues: list[dict[str, object]],
) -> dict[str, object]:
    poem_ids = [str(p["poem_id"]) for p in poems]
    raw_poet_dist = Counter(str(p.get("raw_poet_slug", "")) for p in poems)
    poet_dist = Counter(str(p["poet_slug"]) for p in poems)
    blank_poet_slug_poems = sum(1 for p in poems if not str(p.get("raw_poet_slug", "")).strip())
    couplet_ids = [str(r.get("couplet_id", "")) for r in lines]
    line_ids = [str(r.get("line_id", "")) for r in lines]

    dup_line_ids = len(line_ids) - len(set(line_ids))
    dup_couplet_groups: Counter[str] = Counter()
    for p in poems:
        by_c: dict[str, list[str]] = defaultdict(list)
        for r in p["rows"]:
            by_c[str(r.get("couplet_id"))].append(str(r.get("urdu", "")))
        for vals in by_c.values():
            dup_couplet_groups[" || ".join(vals)] += 1
    dup_couplets = sum(c - 1 for c in dup_couplet_groups.values() if c > 1)

    urdu_line_counts = Counter(str(r.get("urdu", "")).strip() for r in lines)
    dup_urdu_lines = sum(c - 1 for c in urdu_line_counts.values() if c > 1)

    # Check poem-level exact & near-duplicates (Jaccard over Urdu lines ≥ 0.7).
    poem_line_sets = {
        str(p["poem_id"]): {
            str(r.get("urdu", "")).strip() for r in p["rows"] if str(r.get("urdu", "")).strip()
        }
        for p in poems
    }
    exact_dup_poems: list[tuple[str, str]] = []
    near_dup_poems: list[tuple[str, str, float]] = []
    pids = sorted(poem_line_sets)
    for i, a in enumerate(pids):
        sa = poem_line_sets[a]
        for b in pids[i + 1 :]:
            sb = poem_line_sets[b]
            if not sa or not sb:
                continue
            jacc = len(sa & sb) / len(sa | sb)
            if sa == sb:
                exact_dup_poems.append((a, b))
            elif jacc >= 0.5:
                near_dup_poems.append((a, b, round(jacc, 4)))

    missing_scripts = 0
    empty_strings = 0
    ctrl_char_lines = 0
    script_contamination = 0
    bad_urls = 0
    bad_ordering = 0
    flagged_lines = 0
    perm_counts: Counter[str] = Counter()
    review_counts: Counter[str] = Counter()
    split_counts: Counter[str] = Counter()
    non_ascii_unexpected: Counter[str] = Counter()

    for r in lines:
        u = str(r.get("urdu") or "")
        d = str(r.get("devanagari") or "")
        ro = str(r.get("roman") or "")
        if not u.strip() or not d.strip() or not ro.strip():
            empty_strings += 1
        if not _PERSO_ARABIC_RE.search(u) or not _DEVA_RE.search(d) or not _LATIN_RE.search(ro):
            missing_scripts += 1
        if _CTRL_RE.search(u + d + ro):
            ctrl_char_lines += 1
        if (
            _DEVA_RE.search(u)
            or _PERSO_ARABIC_RE.search(d)
            or _BENGALI_RE.search(d)
            or _PERSO_ARABIC_RE.search(ro)
            or _DEVA_RE.search(ro)
        ):
            script_contamination += 1
        url = str(r.get("source_url") or "")
        if not _URL_RE.match(url):
            bad_urls += 1
        if str(r.get("flags") or "").strip():
            flagged_lines += 1
        review_counts[str(r.get("review_status") or "")] += 1
        perm_counts[str(r.get("api_permitted"))] += 1
        split_counts[str(r.get("split") or "")] += 1
        for ch in u:
            cp = ord(ch)
            if cp >= 128 and not (
                0x0600 <= cp <= 0x06FF
                or 0x0750 <= cp <= 0x077F
                or 0xFB50 <= cp <= 0xFDFF
                or cp in {0x200C, 0x200D, 0x2018, 0x2019, 0x201C, 0x201D, 0x2013, 0x2014, 0x2026}
            ):
                non_ascii_unexpected[f"U+{cp:04X}"] += 1

    # Check source ordering inside each poem.
    for p in poems:
        pairs_lines = [(int(r["source_pair"]), int(r["source_line"])) for r in p["rows"]]
        expected = [(i // 2 + 1, i + 1) for i in range(len(p["rows"]))]
        if pairs_lines != expected:
            bad_ordering += 1

    # Distinguish repeated line endings (radif) from true duplication.
    radif_poems = 0
    for p in poems:
        odd_tails = Counter(
            " ".join(str(r.get("urdu", "")).split()[-2:])
            for i, r in enumerate(p["rows"])
            if i % 2 == 1 and len(str(r.get("urdu", "")).split()) >= 2
        )
        if odd_tails and odd_tails.most_common(1)[0][1] >= 3:
            radif_poems += 1

    return {
        "total_ghazals": len(poems),
        "unique_poem_ids": len(set(poem_ids)),
        "total_poets": len(poet_dist),
        "poet_distribution_raw_field": dict(raw_poet_dist.most_common()),
        "blank_poet_slug_poems": blank_poet_slug_poems,
        "poet_distribution_ghazals": dict(poet_dist.most_common()),
        "total_couplets": sum(int(p["couplets_count"]) for p in poems),
        "unique_couplet_ids": len(set(couplet_ids)),
        "total_lines": len(lines),
        "unique_line_ids": len(set(line_ids)),
        "duplicate_line_ids": dup_line_ids,
        "duplicate_urdu_lines": dup_urdu_lines,
        "duplicate_complete_couplets": dup_couplets,
        "exact_duplicate_poems": len(exact_dup_poems),
        "near_duplicate_poem_pairs_jacc_ge_0_5": near_dup_poems,
        "poems_with_repeated_2word_radif": radif_poems,
        "missing_scripts_lines": missing_scripts,
        "empty_script_lines": empty_strings,
        "control_char_lines": ctrl_char_lines,
        "script_contamination_lines": script_contamination,
        "bad_source_urls": bad_urls,
        "bad_ordering_poems": bad_ordering,
        "bundle_consistency_issues": bundle_issues,
        "extraction_flagged_lines": flagged_lines,
        "review_status_counts": dict(review_counts),
        "api_permitted_counts": dict(perm_counts),
        "split_counts": dict(split_counts),
        "unexpected_urdu_codepoints": dict(non_ascii_unexpected.most_common(20)),
    }


def _vocab_and_coverage(
    poems: list[dict[str, object]],
    lines: list[dict[str, object]],
    lex: ReadOnlyLexicon,
) -> dict[str, object]:
    raw_urdu_counter: Counter[str] = Counter()
    norm_urdu_counter: Counter[str] = Counter()
    rom_word_counter: Counter[str] = Counter()
    deva_word_counter: Counter[str] = Counter()
    line_lengths: list[int] = []

    l1_tok = tier_a_tok = tier_b_tok = combined_tok = morph_tok = unknown_tok = multi_cand_tok = 0
    seen_norm_unique: set[str] = set()
    cov_unique_l1: set[str] = set()
    cov_unique_comb: set[str] = set()
    unknown_counter: Counter[str] = Counter()
    growth_curve: list[dict[str, int]] = []
    cum_vocab: set[str] = set()

    for p_idx, p in enumerate(poems, start=1):
        for r in p["rows"]:
            lid = str(r["line_id"])
            u_toks = [
                t for t in tokenise_misra(str(r["urdu"]), line_id=lid) if not t.is_punctuation
            ]
            line_lengths.append(len(u_toks))
            for t in u_toks:
                raw_urdu_counter[t.raw_surface] += 1
                norm_urdu_counter[t.lookup_key] += 1
                seen_norm_unique.add(t.lookup_key)
                cum_vocab.add(t.lookup_key)

                hits = lex.lookup(t.raw_surface)
                if hits:
                    combined_tok += 1
                    cov_unique_comb.add(t.lookup_key)
                    levels = {h["level"] for h in hits}
                    tiers = {h["tier"] for h in hits}
                    if "L1" in levels:
                        l1_tok += 1
                        cov_unique_l1.add(t.lookup_key)
                    if "A" in tiers:
                        tier_a_tok += 1
                    elif "B" in tiers:
                        tier_b_tok += 1
                    if len(hits) > 1:
                        multi_cand_tok += 1
                else:
                    mc = analyse_morphological_candidates(t.raw_surface, lex)
                    if mc:
                        morph_tok += 1
                    else:
                        unknown_tok += 1
                        unknown_counter[t.lookup_key] += 1

            for a in tokenize_target_script(str(r["roman"]), script="roman"):
                if not a.is_punct:
                    rom_word_counter[a.text] += 1
            for a in tokenize_target_script(str(r["devanagari"]), script="devanagari"):
                if not a.is_punct:
                    deva_word_counter[a.text] += 1

        if p_idx in {1, 5, 10, 25, 50, 75, 100, 125, len(poems)}:
            growth_curve.append({"ghazals": p_idx, "unique_norm_urdu": len(cum_vocab)})

    total_tok = sum(norm_urdu_counter.values())
    hapax_norm = sum(1 for c in norm_urdu_counter.values() if c == 1)

    # Projections for top N unknown forms (coverage only; zero additions made).
    ranked_unk = unknown_counter.most_common()
    projections: dict[str, dict[str, object]] = {}
    for k in (25, 50, 100, 250, 500):
        gain = sum(c for _, c in ranked_unk[:k])
        projections[f"top_{k}"] = {
            "added_tokens": gain,
            "projected_token_coverage_pct": round(100 * (combined_tok + gain) / total_tok, 2),
            "projected_with_morph_pct": round(
                100 * (combined_tok + morph_tok + gain) / total_tok, 2
            ),
        }

    # Write private TSV reports.
    _write_tsv(
        OUT_DIR / "word_frequency.tsv",
        ["norm_urdu", "count", "in_lexicon", "lex_candidate_count", "morph_reachable"],
        [
            {
                "norm_urdu": k,
                "count": c,
                "in_lexicon": bool(lex.lookup(k)),
                "lex_candidate_count": len(lex.lookup(k)),
                "morph_reachable": (not bool(lex.lookup(k)))
                and bool(analyse_morphological_candidates(k, lex)),
            }
            for k, c in norm_urdu_counter.most_common()
        ],
    )
    _write_tsv(
        OUT_DIR / "unknown_words.tsv",
        ["rank", "norm_urdu", "count", "pct_of_corpus_tokens", "cumulative_gain_pct"],
        [
            {
                "rank": idx,
                "norm_urdu": k,
                "count": c,
                "pct_of_corpus_tokens": round(100 * c / total_tok, 4),
                "cumulative_gain_pct": round(
                    100 * sum(x[1] for x in ranked_unk[:idx]) / total_tok, 4
                ),
            }
            for idx, (k, c) in enumerate(ranked_unk, start=1)
        ],
    )

    cov_summary = {
        "total_urdu_word_tokens": total_tok,
        "unique_raw_urdu_words": len(raw_urdu_counter),
        "unique_norm_urdu_words": len(norm_urdu_counter),
        "unique_roman_word_forms": len(rom_word_counter),
        "unique_devanagari_word_forms": len(deva_word_counter),
        "mean_words_per_line": round(statistics.mean(line_lengths), 2),
        "median_words_per_line": statistics.median(line_lengths),
        "shortest_line_words": min(line_lengths),
        "longest_line_words": max(line_lengths),
        "hapax_legomena_norm": hapax_norm,
        "hapax_pct_of_unique": round(100 * hapax_norm / len(norm_urdu_counter), 2),
        "vocabulary_growth": growth_curve,
        "l1_token_coverage": f"{l1_tok}/{total_tok} ({round(100 * l1_tok / total_tok, 2)}%)",
        "tier_a_token_coverage": (
            f"{tier_a_tok}/{total_tok} ({round(100 * tier_a_tok / total_tok, 2)}%)"
        ),
        "tier_b_only_token_coverage": (
            f"{tier_b_tok}/{total_tok} ({round(100 * tier_b_tok / total_tok, 2)}%)"
        ),
        "combined_lexical_token_coverage": (
            f"{combined_tok}/{total_tok} ({round(100 * combined_tok / total_tok, 2)}%)"
        ),
        "morph_reachable_tokens": morph_tok,
        "combined_plus_morph_token_pct": round(100 * (combined_tok + morph_tok) / total_tok, 2),
        "unknown_tokens_after_morph": unknown_tok,
        "unknown_unique_words_after_morph": len(unknown_counter),
        "multi_candidate_tokens": multi_cand_tok,
        "unique_vocab_l1_coverage": (
            f"{len(cov_unique_l1)}/{len(seen_norm_unique)} "
            f"({round(100 * len(cov_unique_l1) / len(seen_norm_unique), 2)}%)"
        ),
        "unique_vocab_combined_coverage": (
            f"{len(cov_unique_comb)}/{len(seen_norm_unique)} "
            f"({round(100 * len(cov_unique_comb) / len(seen_norm_unique), 2)}%)"
        ),
        "unknown_top_k_projections": projections,
    }
    (OUT_DIR / "lexical_coverage.json").write_text(
        json.dumps(cov_summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return cov_summary


def _run_alignment_and_analysis(
    lines: list[dict[str, object]],
    lex: ReadOnlyLexicon,
) -> tuple[
    dict[str, object],
    dict[str, object],
    dict[str, object],
    dict[str, object],
    list[dict[str, object]],
]:
    align_status_counts: Counter[str] = Counter()
    fail_reasons_counts: Counter[str] = Counter()
    aligned_src_toks = 0
    total_src_toks = 0
    ambig_tok_mappings = 0
    aligned_jsonl_rows: list[dict[str, object]] = []
    failure_rows: list[dict[str, object]] = []

    # Izafat & connector stats
    rom_iz_total = deva_iz_total = rom_atf_total = deva_atf_total = 0
    rom_comp_total = deva_comp_total = 0
    explicit_word_final_iz = silent_he_iz = vowel_final_iz_cand = persian_plural_iz = 0
    single_iz_lines = chained_iz_lines = chain_3plus_lines = 0
    mixed_iz_atf_lines = multi_conn_lines = postp_after_iz = 0
    connector_inventory_rows: list[dict[str, object]] = []
    izafat_review_rows: list[dict[str, object]] = []
    neg_izafat_review_rows: list[dict[str, object]] = []
    disagreement_rows: list[dict[str, object]] = []
    flagged_inconsistency_rows: list[dict[str, object]] = []

    # Homograph discovery: norm_urdu -> reading pair -> metadata
    reading_obs: dict[str, dict[tuple[str, str], dict[str, object]]] = defaultdict(
        lambda: defaultdict(
            lambda: {"count": 0, "poems": set(), "poets": set(), "sample_ids": [], "contexts": []}
        )
    )

    # Orthographic convention counters
    ortho = Counter()
    # Few-shot category candidates
    fs_cats: dict[str, list[dict[str, object]]] = defaultdict(list)

    for r in lines:
        lid = str(r["line_id"])
        pid = str(r["poem_id"])
        poet = _infer_poet_slug(str(r.get("poet_slug") or ""), pid)
        u = str(r["urdu"])
        rom = str(r["roman"])
        deva = str(r["devanagari"])

        # Connector raw counts
        r_iz = rom.count("-e-")
        d_iz = deva.count("-ए-")
        r_atf = rom.count("-o-")
        d_atf = deva.count("-ओ-")
        r_comp = rom.replace("-e-", "").replace("-o-", "").count("-")
        d_comp = deva.replace("-ए-", "").replace("-ओ-", "").count("-")
        rom_iz_total += r_iz
        deva_iz_total += d_iz
        rom_atf_total += r_atf
        deva_atf_total += d_atf
        rom_comp_total += r_comp
        deva_comp_total += d_comp

        if (r_iz + r_atf + r_comp) >= 2 or (d_iz + d_atf + d_comp) >= 2:
            multi_conn_lines += 1
        if r_iz > 0 and r_atf > 0:
            mixed_iz_atf_lines += 1
        # Chained Izafat check on target tokens
        rom_chains = [tok for tok in rom.split() if tok.count("-e-") >= 2]
        if r_iz >= 1 and not rom_chains:
            single_iz_lines += 1
        if rom_chains:
            chained_iz_lines += 1
            if any(tok.count("-e-") >= 3 for tok in rom_chains):
                chain_3plus_lines += 1

        # Urdu explicit evidence checks
        u_toks = [t for t in tokenise_misra(u, line_id=lid) if not t.is_punctuation]
        for t in u_toks:
            if has_explicit_izafat_mark(t.raw_surface):
                explicit_word_final_iz += 1
                if t.raw_surface.endswith(("\u06c2", "\u06c1\u0654", "\u0647\u0654")):
                    silent_he_iz += 1
            if is_vowel_final_izafat_candidate(t.raw_surface):
                vowel_final_iz_cand += 1
                fs_cats["vowel_final_izafat"].append(
                    {
                        "line_id": lid,
                        "poem_id": pid,
                        "poet": poet,
                        "target": t.raw_surface,
                        "evidence": "vowel_final_candidate",
                    }
                )
            if is_persian_plural_izafat_token(t.raw_surface):
                persian_plural_iz += 1
                fs_cats["persian_plural"].append(
                    {
                        "line_id": lid,
                        "poem_id": pid,
                        "poet": poet,
                        "target": t.raw_surface,
                        "evidence": "haye_token",
                    }
                )
            if TAKHALLUS_MARK in t.raw_surface:
                fs_cats["takhallus"].append(
                    {
                        "line_id": lid,
                        "poem_id": pid,
                        "poet": poet,
                        "target": t.raw_surface,
                        "evidence": "u0614_mark",
                    }
                )
            if "ں" in t.raw_surface or "\u0658" in t.raw_surface:
                fs_cats["nasalisation"].append(
                    {
                        "line_id": lid,
                        "poem_id": pid,
                        "poet": poet,
                        "target": t.raw_surface,
                        "evidence": "noon_ghunna",
                    }
                )
            if "ھ" in t.raw_surface:
                fs_cats["aspirated_consonants"].append(
                    {
                        "line_id": lid,
                        "poem_id": pid,
                        "poet": poet,
                        "target": t.raw_surface,
                        "evidence": "do_chashmi_he",
                    }
                )
            if any(ch in t.raw_surface for ch in "خغزژقفضظ"):
                fs_cats["nuqta_distinctions"].append(
                    {
                        "line_id": lid,
                        "poem_id": pid,
                        "poet": poet,
                        "target": t.raw_surface,
                        "evidence": "nuqta_source_letter",
                    }
                )

        # Orthographic convention audit (non-destructive counts).
        ortho["rom_macron_a"] += rom.count("ā")
        ortho["rom_double_aa"] += len(re.findall(r"aa", rom))
        ortho["rom_macron_i"] += rom.count("ī")
        ortho["rom_double_ii"] += len(re.findall(r"ii", rom))
        ortho["rom_macron_u"] += rom.count("ū")
        ortho["rom_double_uu"] += len(re.findall(r"uu", rom))
        ortho["rom_tilde_n"] += rom.count("ñ")
        ortho["rom_kh_dot"] += rom.count("ḳh")
        ortho["rom_kh_plain"] += len(re.findall(r"(?<!ḳ)kh", rom))
        ortho["rom_x"] += rom.count("x")
        ortho["rom_gh_dot"] += rom.count("ġh")
        ortho["rom_gh_bare"] += len(re.findall(r"ġ(?!h)", rom))
        ortho["rom_sh"] += rom.count("sh")
        ortho["rom_s_acute"] += rom.count("ś")
        ortho["rom_retro_t"] += rom.count("ṭ")
        ortho["rom_upper_T"] += rom.count("T")
        ortho["rom_retro_d"] += rom.count("ḍ")
        ortho["rom_upper_D"] += rom.count("D")
        ortho["rom_retro_r"] += rom.count("ṛ")
        ortho["rom_upper_R"] += rom.count("R")
        ortho["rom_apostrophe_ascii"] += rom.count("'")
        ortho["rom_apostrophe_curly"] += rom.count("\u2019") + rom.count("\u2018")
        ortho["rom_hiatus_dot"] += len(re.findall(r"[A-Za-zāīū]\.[A-Za-zāīū]", rom))
        ortho["deva_nuqta"] += deva.count("\u093c")
        ortho["deva_chandrabindu"] += deva.count("\u0901")
        ortho["deva_anusvara"] += deva.count("\u0902")
        ortho["deva_halant"] += deva.count("\u094d")
        ortho["urdu_silent_he_hamza"] += (
            u.count("\u06c2") + u.count("\u06c1\u0654") + u.count("\u0647\u0654")
        )

        # Monotonic 3-script alignment.
        al = align_three_scripts(
            line_id=lid,
            urdu=u,
            roman=rom,
            devanagari=deva,
            roman_lex_lookup=lex.rom_lookup,
            deva_lex_lookup=lex.deva_lookup,
        )
        align_status_counts[al.status] += 1
        for reason in al.reasons:
            fail_reasons_counts[reason.split(":")[0]] += 1

        content_src_idxs = {i for i, t in enumerate(al.urdu_tokens) if not t.is_punctuation}
        total_src_toks += len(content_src_idxs)
        unaligned_r = set(al.roman.unaligned_src_indices) & content_src_idxs
        unaligned_d = set(al.devanagari.unaligned_src_indices) & content_src_idxs
        aligned_both = content_src_idxs - unaligned_r - unaligned_d
        aligned_src_toks += len(aligned_both)
        ambig_tok_mappings += al.roman.ambiguous_steps + al.devanagari.ambiguous_steps

        # Connector ownership inventory & disagreements.
        for k, conn in sorted(al.roman.connectors_owned.items()):
            connector_inventory_rows.append(
                {
                    "line_id": lid,
                    "token_idx": k,
                    "urdu_surface": al.urdu_tokens[k].raw_surface
                    if k < len(al.urdu_tokens)
                    else "",
                    "roman_connector": conn,
                    "deva_connector": al.devanagari.connectors_owned.get(k, "NONE"),
                }
            )
            if (
                conn == "IZAFAT"
                and k + 2 < len(al.urdu_tokens)
                and al.urdu_tokens[k + 2].lookup_key in _POSTPOSITIONS
            ):
                postp_after_iz += 1
            if conn == "IZAFAT":
                is_exp = has_explicit_izafat_mark(al.urdu_tokens[k].raw_surface)
                cat = "explicit_izafat" if is_exp else "implicit_izafat"
                if k + 1 < len(al.urdu_tokens):
                    pair_txt = (
                        f"{al.urdu_tokens[k].raw_surface} {al.urdu_tokens[k + 1].raw_surface}"
                    )
                    fs_cats[cat].append(
                        {
                            "line_id": lid,
                            "poem_id": pid,
                            "poet": poet,
                            "target": pair_txt,
                            "evidence": al.status,
                        }
                    )
                    izafat_review_rows.append(
                        {
                            "line_id": lid,
                            "poem_id": pid,
                            "poet": poet,
                            "urdu_pair": pair_txt,
                            "kind": cat,
                            "alignment_status": al.status,
                            "deva_connector": al.devanagari.connectors_owned.get(k, "NONE"),
                            "roman_connector": conn,
                        }
                    )
            elif conn == "COMPOUND":
                fs_cats["persian_compounds"].append(
                    {
                        "line_id": lid,
                        "poem_id": pid,
                        "poet": poet,
                        "target": al.urdu_tokens[k].raw_surface,
                        "evidence": al.status,
                    }
                )
            elif conn == "ATF":
                fs_cats["atf"].append(
                    {
                        "line_id": lid,
                        "poem_id": pid,
                        "poet": poet,
                        "target": al.urdu_tokens[k].raw_surface,
                        "evidence": al.status,
                    }
                )

        # Harvest candidate negative-Izafat pairs (unverified; requires_manual_review).
        if al.status == "structurally_aligned":
            for k in range(len(al.urdu_tokens) - 1):
                lt, rt = al.urdu_tokens[k], al.urdu_tokens[k + 1]
                if lt.is_punctuation or rt.is_punctuation:
                    continue
                if k in al.roman.connectors_owned or k in al.devanagari.connectors_owned:
                    continue
                if lt.lookup_key in _POSTPOSITIONS or rt.lookup_key in _POSTPOSITIONS:
                    continue
                if rt.lookup_key in {
                    "ہے",
                    "ہیں",
                    "تھا",
                    "تھی",
                    "تھے",
                    "ہو",
                    "ہوں",
                    "گیا",
                    "گئی",
                    "گئے",
                    "و",
                    "اور",
                    "یا",
                    "نہ",
                    "کہ",
                }:
                    continue
                if len(neg_izafat_review_rows) < 500:
                    neg_izafat_review_rows.append(
                        {
                            "line_id": lid,
                            "poem_id": pid,
                            "poet": poet,
                            "urdu_pair": f"{lt.raw_surface} {rt.raw_surface}",
                            "status": "requires_manual_review",
                            "note": (
                                "No Izafat marker in reference; unverified hard-negative candidate"
                            ),
                        }
                    )

        if str(r.get("flags") or "").strip():
            flagged_inconsistency_rows.append(
                {
                    "source_id": lid,
                    "kind": "extraction_flag",
                    "detail": str(r.get("flags")),
                    "urdu": u,
                    "roman": rom,
                    "devanagari": deva,
                }
            )

        if rom_chains:
            fs_cats["chained_izafat"].append(
                {
                    "line_id": lid,
                    "poem_id": pid,
                    "poet": poet,
                    "target": " ".join(rom_chains),
                    "evidence": al.status,
                }
            )

        if r_iz != d_iz or r_atf != d_atf or not al.cross_script_connector_match:
            disagreement_rows.append(
                {
                    "line_id": lid,
                    "roman_iz": r_iz,
                    "deva_iz": d_iz,
                    "roman_atf": r_atf,
                    "deva_atf": d_atf,
                    "slot_disagreements": "; ".join(al.connector_disagreements),
                    "urdu": u,
                    "roman": rom,
                    "devanagari": deva,
                }
            )

        # Build 1:1 token-level reading observations ONLY from structurally aligned pairs.
        r_1to1 = {
            p.src_indices[0]: p.tgt_surfaces[0]
            for p in al.roman.pairs
            if p.transition == "1:1" and len(p.src_indices) == 1 and len(p.tgt_indices) == 1
        }
        d_1to1 = {
            p.src_indices[0]: p.tgt_surfaces[0]
            for p in al.devanagari.pairs
            if p.transition == "1:1" and len(p.src_indices) == 1 and len(p.tgt_indices) == 1
        }
        if al.status == "structurally_aligned":
            for s_idx in sorted(content_src_idxs):
                if s_idx in r_1to1 and s_idx in d_1to1:
                    u_key = al.urdu_tokens[s_idx].lookup_key
                    pair = (r_1to1[s_idx], d_1to1[s_idx])
                    entry = reading_obs[u_key][pair]
                    entry["count"] = int(entry["count"]) + 1
                    entry["poems"].add(pid)
                    entry["poets"].add(poet)
                    if len(entry["sample_ids"]) < 5:
                        entry["sample_ids"].append(lid)
                        entry["contexts"].append(u)

        aligned_jsonl_rows.append(
            {
                "line_id": lid,
                "poem_id": pid,
                "status": al.status,
                "cross_script_connector_match": al.cross_script_connector_match,
                "reasons": al.reasons,
                "roman_pairs": [
                    {
                        "t": p.transition,
                        "s": p.src_surfaces,
                        "g": p.tgt_surfaces,
                        "c": p.cost,
                        "e": p.evidence,
                    }
                    for p in al.roman.pairs
                ],
                "deva_pairs": [
                    {
                        "t": p.transition,
                        "s": p.src_surfaces,
                        "g": p.tgt_surfaces,
                        "c": p.cost,
                        "e": p.evidence,
                    }
                    for p in al.devanagari.pairs
                ],
            }
        )
        if al.status != "structurally_aligned":
            failure_rows.append(
                {
                    "line_id": lid,
                    "status": al.status,
                    "reasons": "; ".join(al.reasons),
                    "urdu": u,
                    "roman": rom,
                    "devanagari": deva,
                }
            )

    # Save alignment outputs.
    (OUT_DIR / "aligned_tokens.jsonl").write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in aligned_jsonl_rows) + "\n",
        encoding="utf-8",
    )
    _write_tsv(
        OUT_DIR / "alignment_failures.tsv",
        ["line_id", "status", "reasons", "urdu", "roman", "devanagari"],
        failure_rows,
    )
    align_summary = {
        "total_lines": len(lines),
        "status_counts": dict(align_status_counts),
        "aligned_source_tokens_both_scripts": aligned_src_toks,
        "total_source_content_tokens": total_src_toks,
        "aligned_source_token_pct": round(100 * aligned_src_toks / max(1, total_src_toks), 2),
        "ambiguous_dp_steps": ambig_tok_mappings,
        "cross_script_connector_disagreements_lines": len(disagreement_rows),
        "failure_reason_counts": dict(fail_reasons_counts.most_common()),
    }
    (OUT_DIR / "alignment_summary.json").write_text(
        json.dumps(align_summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Save Izafat & connector reports.
    _write_tsv(
        OUT_DIR / "connector_inventory.tsv",
        ["line_id", "token_idx", "urdu_surface", "roman_connector", "deva_connector"],
        connector_inventory_rows,
    )
    _write_tsv(
        OUT_DIR / "izafat_candidates_review.tsv",
        [
            "line_id",
            "poem_id",
            "poet",
            "urdu_pair",
            "kind",
            "alignment_status",
            "deva_connector",
            "roman_connector",
        ],
        izafat_review_rows,
    )
    _write_tsv(
        OUT_DIR / "negative_izafat_candidates_review.tsv",
        ["line_id", "poem_id", "poet", "urdu_pair", "status", "note"],
        neg_izafat_review_rows,
    )
    _write_tsv(
        OUT_DIR / "flagged_inconsistencies.tsv",
        ["source_id", "kind", "detail", "urdu", "roman", "devanagari"],
        flagged_inconsistency_rows,
    )
    _write_tsv(
        OUT_DIR / "connector_disagreements.tsv",
        [
            "line_id",
            "roman_iz",
            "deva_iz",
            "roman_atf",
            "deva_atf",
            "slot_disagreements",
            "urdu",
            "roman",
            "devanagari",
        ],
        disagreement_rows,
    )
    iz_stats = {
        "roman_izafat_e": rom_iz_total,
        "devanagari_izafat_e": deva_iz_total,
        "roman_atf_o": rom_atf_total,
        "devanagari_atf_o": deva_atf_total,
        "roman_compound_hyphens": rom_comp_total,
        "devanagari_compound_hyphens": deva_comp_total,
        "explicit_urdu_word_final_izafat_tokens": explicit_word_final_iz,
        "silent_he_izafat_tokens": silent_he_iz,
        "vowel_final_izafat_candidate_tokens": vowel_final_iz_cand,
        "persian_plural_haye_tokens": persian_plural_iz,
        "single_izafat_lines": single_iz_lines,
        "chained_izafat_lines": chained_iz_lines,
        "three_plus_izafat_chain_lines": chain_3plus_lines,
        "mixed_izafat_and_atf_lines": mixed_iz_atf_lines,
        "multi_connector_lines": multi_conn_lines,
        "postposition_after_izafat_count": postp_after_iz,
        "cross_script_disagreement_lines": len(disagreement_rows),
    }
    (OUT_DIR / "izafat_statistics.json").write_text(
        json.dumps(iz_stats, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (OUT_DIR / "grammatical_patterns.json").write_text(
        json.dumps({"orthographic_conventions": dict(ortho)}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    # Homograph & pronunciation variant discovery.
    homograph_rows: list[dict[str, object]] = []
    missing_cand_rows: list[dict[str, object]] = []
    pron_jsonl: list[dict[str, object]] = []
    probe_report: dict[str, dict[str, object]] = {}

    for u_key, pairs_map in sorted(reading_obs.items()):
        unique_pairs = sorted(pairs_map.items(), key=lambda kv: -int(kv[1]["count"]))
        lex_hits = lex.lookup(u_key)
        rom_forms = {canonicalize_roman_token(p[0]).lower() for p, _ in unique_pairs}
        deva_forms = {p[1] for p, _ in unique_pairs}
        if u_key in _HOMOGRAPH_PROBES:
            probe_report[u_key] = {
                "distinct_target_pairs": len(unique_pairs),
                "distinct_canon_roman": len(rom_forms),
                "distinct_deva": len(deva_forms),
                "total_aligned_occ": sum(int(m["count"]) for _, m in unique_pairs),
                "lexicon_candidates": len(lex_hits),
            }
        if len(unique_pairs) > 1:
            cat = (
                "orthographic_or_roman_convention"
                if len(deva_forms) == 1 and len(rom_forms) == 1
                else "pronunciation_or_reference_variation"
            )
            all_poems = set().union(*(m["poems"] for _, m in unique_pairs))
            all_poets = set().union(*(m["poets"] for _, m in unique_pairs))
            homograph_rows.append(
                {
                    "urdu_key": u_key,
                    "distinct_pairs": len(unique_pairs),
                    "roman_readings": " | ".join(
                        f"{p[0]}({m['count']})" for p, m in unique_pairs[:6]
                    ),
                    "deva_readings": " | ".join(
                        f"{p[1]}({m['count']})" for p, m in unique_pairs[:6]
                    ),
                    "poems": len(all_poems),
                    "poets": len(all_poets),
                    "in_lexicon": len(lex_hits),
                    "classification": cat,
                    "review_status": "pending",
                }
            )
            pron_jsonl.append(
                {
                    "urdu_key": u_key,
                    "classification": cat,
                    "lexicon_count": len(lex_hits),
                    "readings": [
                        {
                            "roman": p[0],
                            "devanagari": p[1],
                            "count": m["count"],
                            "poems": len(m["poems"]),
                            "poets": len(m["poets"]),
                            "sample_ids": m["sample_ids"],
                        }
                        for p, m in unique_pairs
                    ],
                }
            )
            if len(unique_pairs) >= 2 and len(deva_forms) > 1:
                fs_cats["homographs"].append(
                    {
                        "line_id": unique_pairs[0][1]["sample_ids"][0],
                        "poem_id": next(iter(unique_pairs[0][1]["poems"])),
                        "poet": next(iter(unique_pairs[0][1]["poets"])),
                        "target": u_key,
                        "evidence": cat,
                    }
                )
        if not lex_hits:
            top_pair, top_meta = unique_pairs[0]
            missing_cand_rows.append(
                {
                    "urdu_key": u_key,
                    "count": sum(int(m["count"]) for _, m in unique_pairs),
                    "observed_roman": top_pair[0],
                    "observed_deva": top_pair[1],
                    "poems": len(top_meta["poems"]),
                    "review_status": "pending",
                }
            )

    _write_tsv(
        OUT_DIR / "possible_homographs.tsv",
        [
            "urdu_key",
            "distinct_pairs",
            "roman_readings",
            "deva_readings",
            "poems",
            "poets",
            "in_lexicon",
            "classification",
            "review_status",
        ],
        homograph_rows,
    )
    (OUT_DIR / "pronunciation_variants.jsonl").write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in pron_jsonl) + "\n",
        encoding="utf-8",
    )
    missing_cand_rows.sort(key=lambda r: -int(r["count"]))
    _write_tsv(
        OUT_DIR / "missing_lexical_candidates.tsv",
        ["urdu_key", "count", "observed_roman", "observed_deva", "poems", "review_status"],
        missing_cand_rows,
    )

    homograph_summary = {
        "possible_homograph_keys_total": len(homograph_rows),
        "pronunciation_or_ref_variation_keys": sum(
            1
            for h in homograph_rows
            if h["classification"] == "pronunciation_or_reference_variation"
        ),
        "roman_or_ortho_convention_keys": sum(
            1 for h in homograph_rows if h["classification"] == "orthographic_or_roman_convention"
        ),
        "missing_lexical_candidate_keys_aligned": len(missing_cand_rows),
        "probe_words": probe_report,
    }

    # Dynamic few-shot feasibility counts across all 16 requested categories.
    all_fs_keys = [
        "implicit_izafat",
        "explicit_izafat",
        "negative_izafat",
        "chained_izafat",
        "persian_compounds",
        "atf",
        "homographs",
        "poetic_contractions",
        "classical_pronunciation",
        "nasalisation",
        "aspirated_consonants",
        "nuqta_distinctions",
        "persian_plural",
        "poetic_inversion",
        "takhallus",
        "vowel_final_izafat",
    ]
    fs_summary: dict[str, dict[str, object]] = {}
    for k in all_fs_keys:
        items = fs_cats.get(k, [])
        uniq = {str(x["target"]) for x in items}
        poems_set = {str(x["poem_id"]) for x in items}
        poets_set = {str(x["poet"]) for x in items}
        fs_summary[k] = {
            "raw_occurrences": len(items),
            "unique_constructions": len(uniq),
            "distinct_poems": len(poems_set),
            "distinct_poets": len(poets_set),
            "approved_examples": 0,
            "api_permitted_examples": 0,
        }

    return (
        align_summary,
        iz_stats,
        dict(ortho),
        {"homographs": homograph_summary, "few_shot": fs_summary},
        (disagreement_rows + []),
    )


def _propose_splits(
    poems: list[dict[str, object]],
    near_dup_pairs: list[tuple[str, str, float]] | list[list[object]],
) -> dict[str, object]:
    """Propose poem-level 70/15/15 split + author-held-out plan with duplicate grouping."""
    rng = random.Random(42)

    # Union-Find to keep exact/near-duplicate poems in the same split cluster.
    parent = {str(p["poem_id"]): str(p["poem_id"]) for p in poems}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    # Also catch exact duplicate poem line sets.
    by_sig: dict[frozenset[str], str] = {}
    for p in poems:
        pid = str(p["poem_id"])
        sig = frozenset(
            str(r.get("urdu", "")).strip() for r in p["rows"] if str(r.get("urdu", "")).strip()
        )
        if sig in by_sig:
            union(pid, by_sig[sig])
        else:
            by_sig[sig] = pid
    for pair in near_dup_pairs:
        a, b = str(pair[0]), str(pair[1])
        if a in parent and b in parent:
            union(a, b)

    clusters_by_poet: dict[str, list[list[str]]] = defaultdict(list)
    by_root: dict[str, list[str]] = defaultdict(list)
    poet_of = {str(p["poem_id"]): str(p["poet_slug"]) for p in poems}
    for pid in sorted(parent):
        by_root[find(pid)].append(pid)
    for members in by_root.values():
        poet = poet_of[members[0]]
        clusters_by_poet[poet].append(sorted(members))

    irfan_clusters = sorted(clusters_by_poet["irfan-siddiqi"])
    shakeb = [m for cl in clusters_by_poet["shakeb-jalali"] for m in cl]
    ahmad = [m for cl in clusters_by_poet["ahmad-mushtaq"] for m in cl]
    irfan_all = [m for cl in irfan_clusters for m in cl]

    # Previously manually inspected Ahmad Mushtaq ghazal MUST be dev-only.
    rng.shuffle(irfan_clusters)
    n_c = len(irfan_clusters)
    c_dev = irfan_clusters[: round(n_c * 0.15)]
    c_test = irfan_clusters[round(n_c * 0.15) : round(n_c * 0.30)]
    c_bank = irfan_clusters[round(n_c * 0.30) :]
    i_dev = sorted(m for cl in c_dev for m in cl)
    i_test = sorted(m for cl in c_test for m in cl)
    i_bank = sorted(m for cl in c_bank for m in cl)

    plan = {
        "note": (
            "PROPOSED PLANNING SPLIT ONLY. Original corpus split fields remain 'unassigned'. "
            "Duplicate/near-duplicate poems are grouped into the same split cluster. "
            "scan_04.png stays completely separate."
        ),
        "seed": 42,
        "duplicate_clusters_merged": len(poems) - len(by_root),
        "stratified_poem_level_70_15_15": {
            "example_bank": i_bank,
            "dev": sorted(ahmad + i_dev),
            "held_out_eval": sorted(i_test + shakeb),
            "counts": {
                "example_bank": len(i_bank),
                "dev": len(ahmad) + len(i_dev),
                "held_out_eval": len(i_test) + len(shakeb),
            },
        },
        "author_held_out_alternative": {
            "example_bank_and_dev_poets": ["irfan-siddiqi", "ahmad-mushtaq"],
            "author_held_out_eval_poet": ["shakeb-jalali"],
            "counts": {
                "irfan_siddiqi_ghazals": len(irfan_all),
                "ahmad_mushtaq_dev_only": len(ahmad),
                "shakeb_jalali_held_out": len(shakeb),
            },
        },
    }
    (OUT_DIR / "proposed_splits.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    return {
        "stratified_counts": plan["stratified_poem_level_70_15_15"]["counts"],
        "duplicate_clusters_merged": plan["duplicate_clusters_merged"],
        "author_held_out_counts": plan["author_held_out_alternative"]["counts"],
        "ahmad_mushtaq_forced_dev_only": True,
    }


def _build_review_sheets(
    struct_summary: dict[str, object],
    cov_summary: dict[str, object],
) -> dict[str, object]:
    """Create 8-sheet Excel-compatible UTF-8-BOM TSV review collection + 100-item queue."""
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    _write_tsv(
        REVIEW_DIR / "01_corpus_summary.tsv",
        ["metric", "value"],
        [
            {"metric": k, "value": json.dumps(v, ensure_ascii=False)}
            for k, v in {**struct_summary, **cov_summary}.items()
        ],
    )
    # Sheet 07: conflicting homograph readings + extraction flags + connector disagreements.
    inconsistency_rows: list[dict[str, object]] = []
    for src_name, kind_label, key_col, detail_col, limit in (
        (
            "connector_disagreements.tsv",
            "cross_script_connector_disagreement",
            "line_id",
            "slot_disagreements",
            50,
        ),
        ("flagged_inconsistencies.tsv", "extraction_flag", "source_id", "detail", 50),
        (
            "possible_homographs.tsv",
            "conflicting_target_readings",
            "urdu_key",
            "roman_readings",
            100,
        ),
    ):
        src = OUT_DIR / src_name
        if not src.exists():
            continue
        with src.open("r", encoding="utf-8-sig", newline="") as f:
            for r in list(csv.DictReader(f, delimiter="\t"))[:limit]:
                inconsistency_rows.append(
                    {
                        "source_id": r.get(key_col, ""),
                        "kind": kind_label,
                        "detail": r.get(detail_col, ""),
                        "corrected_reading": "",
                        "reviewer_notes": "",
                        "approval_status": "pending",
                        "external_api_permission": "false",
                    }
                )
    _write_tsv(
        REVIEW_DIR / "07_suspected_reference_inconsistencies.tsv",
        [
            "source_id",
            "kind",
            "detail",
            "corrected_reading",
            "reviewer_notes",
            "approval_status",
            "external_api_permission",
        ],
        inconsistency_rows,
    )

    # Copy all derived review slices into review/ with blank approval & api permission columns.
    for src_name, dst_name in (
        ("unknown_words.tsv", "02_high_freq_unknown_words.tsv"),
        ("possible_homographs.tsv", "03_possible_homographs.tsv"),
        ("izafat_candidates_review.tsv", "04_izafat_candidates.tsv"),
        ("negative_izafat_candidates_review.tsv", "05_negative_izafat_candidates.tsv"),
        ("connector_disagreements.tsv", "06_cross_script_disagreements.tsv"),
        ("alignment_failures.tsv", "08_alignment_failures.tsv"),
    ):
        src = OUT_DIR / src_name
        if src.exists():
            with src.open("r", encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f, delimiter="\t"))
            if rows:
                cols = list(rows[0].keys()) + [
                    "corrected_reading",
                    "reviewer_notes",
                    "approval_status",
                    "external_api_permission",
                ]
                for r in rows:
                    r.setdefault("corrected_reading", "")
                    r.setdefault("reviewer_notes", "")
                    r["approval_status"] = "pending"
                    r["external_api_permission"] = "false"
                _write_tsv(REVIEW_DIR / dst_name, cols, rows[:150])

    # Build prioritised 100-item review queue (zero pre-approved!).
    queue: list[dict[str, object]] = []
    for name, cat, limit in (
        ("possible_homographs.tsv", "homograph", 30),
        ("unknown_words.tsv", "unknown_word", 30),
        ("connector_disagreements.tsv", "cross_script_disagreement", 15),
        ("alignment_failures.tsv", "alignment_failure", 15),
        ("izafat_candidates_review.tsv", "izafat_candidate", 10),
        ("negative_izafat_candidates_review.tsv", "negative_izafat_candidate", 10),
    ):
        p = OUT_DIR / name
        if not p.exists():
            continue
        with p.open("r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        for r in rows[:limit]:
            if len(queue) >= 100:
                break
            queue.append(
                {
                    "priority_rank": len(queue) + 1,
                    "source_id": r.get("line_id") or r.get("urdu_key") or r.get("norm_urdu", ""),
                    "target": r.get("urdu_pair")
                    or r.get("urdu_key")
                    or r.get("norm_urdu")
                    or r.get("slot_disagreements", ""),
                    "proposed_category": cat,
                    "supporting_evidence": r.get("count")
                    or r.get("reasons")
                    or r.get("kind")
                    or r.get("classification", ""),
                    "corrected_reading": "",
                    "human_reviewer_notes": "",
                    "approval_status": "pending",
                    "external_api_permission": "false",
                }
            )
    _write_tsv(
        REVIEW_DIR / "00_prioritised_review_queue_100.tsv",
        [
            "priority_rank",
            "source_id",
            "target",
            "proposed_category",
            "supporting_evidence",
            "corrected_reading",
            "human_reviewer_notes",
            "approval_status",
            "external_api_permission",
        ],
        queue[:100],
    )
    sheet_names = sorted(p.name for p in REVIEW_DIR.glob("*.tsv"))
    return {
        "review_dir": str(REVIEW_DIR),
        "prioritised_queue_items": min(100, len(queue)),
        "sheets": sheet_names,
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    poems, lines, bundle_issues = _load_corpus()
    struct_summary = _structural_audit(poems, lines, bundle_issues)

    lex = ReadOnlyLexicon(LEXICON_DB)
    try:
        cov_summary = _vocab_and_coverage(poems, lines, lex)
        align_summary, iz_stats, ortho_stats, extra, _ = _run_alignment_and_analysis(lines, lex)
    finally:
        lex.close()

    split_summary = _propose_splits(
        poems, struct_summary.get("near_duplicate_poem_pairs_jacc_ge_0_5", [])
    )
    review_summary = _build_review_sheets(struct_summary, cov_summary)

    aggregate = {
        "structural": struct_summary,
        "coverage": cov_summary,
        "alignment": align_summary,
        "izafat_and_connectors": iz_stats,
        "orthographic_conventions": ortho_stats,
        "homographs": extra["homographs"],
        "few_shot_feasibility": extra["few_shot"],
        "proposed_splits": split_summary,
        "review_artifacts": review_summary,
    }
    (OUT_DIR / "aggregate_public_summary.json").write_text(
        json.dumps(aggregate, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(aggregate, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
