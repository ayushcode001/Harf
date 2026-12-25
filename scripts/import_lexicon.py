"""Reproducible importer for L1 (seed) + L2 (qmmughal/urdu-open-lexicon, CC BY-SA 4.0).

Run via:
    uv run --with pyarrow python -X utf8 scripts/import_lexicon.py

Raw parquets stay in gitignored `data/raw/urdu_open_lexicon/`.
Output SQLite DB lives in gitignored `local_cache/lexicon.sqlite3`.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.linguistics.lexical_store import LexicalStore, MwePhraseRecord  # noqa: E402
from app.linguistics.unicode_utils import (  # noqa: E402
    VOCALISATION_MARKS,
    normalise_lookup_key,
)

RAW_DIR = PROJECT_ROOT / "data" / "raw" / "urdu_open_lexicon"
SEED_PATH = PROJECT_ROOT / "data" / "lexicon" / "seed_urdu_lexicon.json"
DB_PATH = PROJECT_ROOT / "local_cache" / "lexicon.sqlite3"
MANIFEST_PATH = RAW_DIR / "download_manifest.json"
REPORT_PATH = PROJECT_ROOT / "local_cache" / "lexicon_import_report.json"

_PERSO_ARABIC_RE = re.compile(
    r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]"
)
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_BENGALI_RE = re.compile(r"[\u0980-\u09FF]")
_BAD_CTRL_RE = re.compile(r"[\u0000-\u0008\u000B\u000C\u000E-\u001F\uFFFD]")


def _clean_str(val: Any) -> str:
    if val is None:
        return ""
    return unicodedata.normalize("NFC", str(val).strip())


def _normalise_roman_wiktionary(rom: str) -> str:
    """Lightly normalise Wiktionary tilde nasalisation without blind vowel rewriting."""
    return rom.replace("a͠i", "aiñ").replace("ā̃", "āñ").replace("ū̃", "ūñ").replace("ī̃", "īñ")


def _validate_entry(urdu: str, roman: str, deva: str) -> str | None:
    if not urdu or not _PERSO_ARABIC_RE.search(urdu):
        return "missing_or_non_urdu_headword"
    if _BAD_CTRL_RE.search(urdu) or _BAD_CTRL_RE.search(roman) or _BAD_CTRL_RE.search(deva):
        return "malformed_unicode"
    if " " in urdu.strip():
        return "multiword_phrase_skipped"
    if not roman and not deva:
        return "empty_pronunciation"
    if roman and (_PERSO_ARABIC_RE.search(roman) or _DEVANAGARI_RE.search(roman)):
        return "script_contamination_roman"
    if deva and (_PERSO_ARABIC_RE.search(deva) or _BENGALI_RE.search(deva)):
        return "script_contamination_devanagari"
    return None


def main() -> int:
    import pyarrow.parquet as pq

    if not RAW_DIR.exists():
        print(f"ERROR: Raw dataset directory missing: {RAW_DIR}", file=sys.stderr)
        return 2

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    store = LexicalStore(DB_PATH)
    l1_count = store.load_seed_json(SEED_PATH)

    # Index G2P IPA & etymology families for enrichment
    ipa_map: dict[tuple[str, str], str] = {}
    for split in ("train", "validation", "test"):
        p = RAW_DIR / "data" / "g2p" / f"{split}-00000-of-00001.parquet"
        if not p.exists():
            continue
        for row in pq.read_table(p).to_pylist():
            w = _clean_str(row.get("word"))
            dw = _clean_str(row.get("diacritized_word")) or w
            ipa = _clean_str(row.get("ipa"))
            if w and ipa:
                ipa_map[(w, dw)] = ipa

    etym_map: dict[str, str] = {}
    etym_p = RAW_DIR / "data" / "etymology" / "train-00000-of-00001.parquet"
    if etym_p.exists():
        for row in pq.read_table(etym_p).to_pylist():
            w = _clean_str(row.get("word"))
            fam = _clean_str(row.get("primary_origin_family"))
            if w and fam and fam != "Unknown":
                etym_map[w] = fam

    rows_to_insert: list[tuple[Any, ...]] = []
    seen_sigs: set[tuple[str, str, str, str]] = set()
    rejected: Counter[str] = Counter()
    accepted_by_cfg: Counter[str] = Counter()

    # 1. Primary: `lexicon` config (highest quality headwords with IPA, etymology, POS)
    lex_p = RAW_DIR / "data" / "lexicon" / "train-00000-of-00001.parquet"
    for row in pq.read_table(lex_p).to_pylist():
        urdu = _clean_str(row.get("word"))
        voc = _clean_str(row.get("diacritized_word")) or urdu
        rom = _normalise_roman_wiktionary(_clean_str(row.get("romanization")))
        deva = _clean_str(row.get("devanagari"))
        err = _validate_entry(urdu, rom, deva)
        if err:
            rejected[f"lexicon:{err}"] += 1
            continue
        lkey = normalise_lookup_key(urdu)
        sig = (lkey, voc, rom, deva)
        if sig in seen_sigs:
            rejected["lexicon:duplicate"] += 1
            continue
        seen_sigs.add(sig)
        ipa_list = row.get("ipa") or []
        ipa = str(ipa_list[0]) if ipa_list else ipa_map.get((urdu, voc))
        fams = row.get("origin_families") or []
        etym = str(fams[0]) if fams else etym_map.get(urdu)
        pos = _clean_str(row.get("pos")) or None
        defs = row.get("definitions") or []
        gloss = str(defs[0])[:60] if defs else None
        rows_to_insert.append(
            (
                urdu,
                lkey,
                voc,
                ipa or voc,
                deva or None,
                rom or None,
                pos,
                etym,
                gloss,
                "L2",
                "A",
                "qmmughal/urdu-open-lexicon:lexicon",
                "open_lexicon_headword",
                "unreviewed",
                "[]",
            )
        )
        accepted_by_cfg["lexicon_tier_A"] += 1

    # 1b. Multiword Expression (MWE) recovery from `lexicon` config
    mwe_records: list[MwePhraseRecord] = []
    seen_mwe: set[tuple[str, tuple[str, ...]]] = set()
    for row in pq.read_table(lex_p).to_pylist():
        urdu = _clean_str(row.get("word"))
        rom = _normalise_roman_wiktionary(_clean_str(row.get("romanization")))
        if " " not in urdu or not rom:
            continue
        ur_toks = [normalise_lookup_key(t) for t in urdu.split() if t.strip()]
        if not (2 <= len(ur_toks) <= 4):
            rejected["mwe:length_out_of_range"] += 1
            continue
        # Extract reliable explicit connector patterns only from clean 2- or 3-token phrases
        pattern: list[str] | None = None
        ev_type = ""
        if len(ur_toks) == 2 and "-e-" in rom:
            pattern = ["IZAFAT"]
            ev_type = "izafat_phrase"
        elif len(ur_toks) == 3 and ur_toks[1] == "و" and "-o-" in rom:
            pattern = ["ATF"]
            ev_type = "atf_phrase"
        elif (
            len(ur_toks) == 2
            and "-" in rom
            and "-e-" not in rom
            and "-o-" not in rom
            # Exclude Arabic al- phrases like bait-ul-muqaddas from naive COMPOUND
            and not any(tag in rom for tag in ("-ul-", "-ud-", "-ur-", "-us-", "-un-", "-i "))
        ):
            pattern = ["COMPOUND"]
            ev_type = "compound_phrase"
        if pattern is None:
            rejected["mwe:no_clean_boundary_pattern"] += 1
            continue
        norm_phrase = " ".join(ur_toks)
        key = (norm_phrase, tuple(pattern))
        if key in seen_mwe:
            rejected["mwe:duplicate"] += 1
            continue
        seen_mwe.add(key)
        mwe_records.append(
            MwePhraseRecord(
                source_phrase=urdu,
                norm_phrase=norm_phrase,
                token_count=len(ur_toks),
                boundary_pattern=pattern,
                roman_hint=rom,
                evidence_type=ev_type,
                provenance="qmmughal/urdu-open-lexicon:lexicon_mwe",
                verification_level="open_lexicon_unreviewed",
            )
        )
        accepted_by_cfg[f"mwe:{ev_type}"] += 1

    # 2. Secondary: `transliteration` config — Tier A (dual-script) & clean Tier B (vocalised+Roman)
    for split in ("train", "validation", "test"):
        tp = RAW_DIR / "data" / "transliteration" / f"{split}-00000-of-00001.parquet"
        if not tp.exists():
            continue
        for row in pq.read_table(tp).to_pylist():
            stype = _clean_str(row.get("source_type"))
            urdu = _clean_str(row.get("urdu"))
            raw_voc = _clean_str(row.get("urdu_diacritized"))
            voc = raw_voc or urdu
            rom = _normalise_roman_wiktionary(_clean_str(row.get("roman_urdu")))
            deva = _clean_str(row.get("devanagari"))
            err = _validate_entry(urdu, rom, deva)
            if err:
                rejected[f"transliteration:{err}"] += 1
                continue
            tier = "A" if deva else "B"
            if tier == "B":
                # Strict Tier-B quality filter: must have explicit diacritics in urdu_diacritized
                # and plausible length ratio to reject noisy alignments like کیا -> kaun
                if not raw_voc or not any(ch in VOCALISATION_MARKS for ch in raw_voc):
                    rejected["transliteration:tier_b_no_diacritics"] += 1
                    continue
                if len(rom) < max(1, len(normalise_lookup_key(urdu)) - 1):
                    rejected["transliteration:tier_b_short_roman"] += 1
                    continue
            lkey = normalise_lookup_key(urdu)
            sig = (lkey, voc, rom, deva)
            if sig in seen_sigs:
                rejected["transliteration:duplicate"] += 1
                continue
            seen_sigs.add(sig)
            pos = _clean_str(row.get("pos")) or None
            ipa = ipa_map.get((urdu, voc))
            etym = etym_map.get(urdu)
            rows_to_insert.append(
                (
                    urdu,
                    lkey,
                    voc,
                    ipa or voc,
                    deva or None,
                    rom or None,
                    pos,
                    etym,
                    None,
                    "L2",
                    tier,
                    f"qmmughal/urdu-open-lexicon:transliteration:{stype}",
                    "open_lexicon_headword" if tier == "A" else "open_lexicon_tier_b_inflection",
                    "unreviewed",
                    "[]",
                )
            )
            accepted_by_cfg[f"transliteration_tier_{tier}"] += 1

    # Replace all L2 rows & MWE phrases atomically
    store._conn.execute("DELETE FROM lex_entries WHERE level = 'L2'")
    store._conn.executemany(
        """
        INSERT INTO lex_entries(
            urdu, lookup_key, vocalised_urdu, phonemic_reading,
            devanagari, roman, pos, etymology, gloss_hint,
            level, tier, source, confidence_category, review_status, variants_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows_to_insert,
    )
    store._conn.commit()
    mwe_count = store.replace_mwe_phrases(
        mwe_records, provenance="qmmughal/urdu-open-lexicon:lexicon_mwe"
    )
    store.set_meta("l2_source", manifest["source"])
    store.set_meta("l2_revision", manifest["revision"])
    store.set_meta("l2_license", manifest["license"])

    report = {
        "source": manifest["source"],
        "revision": manifest["revision"],
        "license": manifest["license"],
        "download_total_bytes": sum(f["bytes"] for f in manifest["files"]),
        "l1_seed_readings": l1_count,
        "l2_tier_a_readings": store.count_entries("L2", tier="A"),
        "l2_tier_b_readings": store.count_entries("L2", tier="B"),
        "mwe_phrases_inserted": mwe_count,
        "accepted_by_config": dict(accepted_by_cfg),
        "rejected_counts": dict(sorted(rejected.items())),
        "total_db_readings": store.count_entries(),
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
