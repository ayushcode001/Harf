"""Three-level, quality-tiered SQLite lexical & MWE store for Harf (M5/M6).

Levels:
  L1 — Harf curated seed lexicon (`data/lexicon/seed_urdu_lexicon.json`)
  L2 — Open-licensed external lexicon (`qmmughal/urdu-open-lexicon`, CC BY-SA 4.0)
  L3 — Separate unverified contextual fallback cache (never auto-promoted)

Quality tiers:
  A — Reliable pronunciation with both Devanagari & Roman target renderings
  B — Reliable pronunciation with one missing target rendering (e.g., vocalised + Roman)
  C — Morphological / lexical evidence only (no complete pronunciation)
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections import Counter
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from app.linguistics.unicode_utils import normalise_lookup_key, tokenise_misra

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS lex_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    urdu TEXT NOT NULL,
    lookup_key TEXT NOT NULL,
    vocalised_urdu TEXT NOT NULL,
    phonemic_reading TEXT,
    devanagari TEXT,
    roman TEXT,
    pos TEXT,
    etymology TEXT,
    gloss_hint TEXT,
    level TEXT NOT NULL,           -- 'L1' or 'L2'
    tier TEXT NOT NULL DEFAULT 'A', -- 'A', 'B', 'C'
    source TEXT NOT NULL,
    confidence_category TEXT NOT NULL,
    review_status TEXT NOT NULL,
    variants_json TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_lex_lookup ON lex_entries(lookup_key);
CREATE INDEX IF NOT EXISTS idx_lex_urdu ON lex_entries(urdu);

CREATE TABLE IF NOT EXISTS lex_compounds (
    left_key TEXT NOT NULL,
    right_key TEXT NOT NULL,
    source TEXT NOT NULL,
    PRIMARY KEY (left_key, right_key)
);

CREATE TABLE IF NOT EXISTS mwe_phrases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    norm_phrase TEXT NOT NULL,
    source_phrase TEXT NOT NULL,
    token_count INTEGER NOT NULL,
    boundary_pattern_json TEXT NOT NULL,
    roman_hint TEXT,
    evidence_type TEXT NOT NULL,
    provenance TEXT NOT NULL,
    verification_level TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mwe_norm ON mwe_phrases(norm_phrase);

CREATE TABLE IF NOT EXISTS lex_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS l3_fallback_cache (
    lookup_key TEXT PRIMARY KEY,
    surface_form TEXT NOT NULL,
    vocalised_urdu TEXT NOT NULL,
    phonemic_reading TEXT NOT NULL,
    devanagari TEXT,
    roman TEXT,
    model_id TEXT NOT NULL,
    validation_status TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS l3_candidate_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lookup_key TEXT NOT NULL,
    surface_form TEXT NOT NULL,
    vocalised_urdu TEXT NOT NULL,
    phonemic_reading TEXT NOT NULL,
    devanagari TEXT,
    roman TEXT,
    model_id TEXT NOT NULL,
    normalisation_version TEXT NOT NULL DEFAULT 'harf_norm_v1',
    schema_version TEXT NOT NULL DEFAULT 'v2',
    validation_status TEXT NOT NULL,
    review_status TEXT NOT NULL DEFAULT 'unreviewed',
    created_at TEXT NOT NULL,
    UNIQUE(lookup_key, vocalised_urdu, roman, devanagari, normalisation_version, schema_version)
);
CREATE INDEX IF NOT EXISTS idx_l3_cand_lookup ON l3_candidate_cache(lookup_key);

CREATE TABLE IF NOT EXISTS l3_decision_cache (
    context_fingerprint TEXT NOT NULL,
    token_position INTEGER NOT NULL,
    lookup_key TEXT NOT NULL,
    model_id TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    normalisation_version TEXT NOT NULL,
    selected_vocalised_urdu TEXT NOT NULL,
    selected_devanagari TEXT,
    selected_roman TEXT,
    review_status TEXT NOT NULL DEFAULT 'unreviewed',
    created_at TEXT NOT NULL,
    PRIMARY KEY (
        context_fingerprint,
        token_position,
        lookup_key,
        model_id,
        prompt_version,
        normalisation_version
    )
);
"""

L3_CACHE_SCHEMA_VERSION = "v2"
L3_NORMALISATION_VERSION = "harf_norm_v1"


class StoredReading(BaseModel):
    """One lexical reading returned from SQLite with full provenance and tier."""

    reading_id: str
    urdu: str
    lookup_key: str
    vocalised_urdu: str
    phonemic_reading: str | None = None
    devanagari: str | None = None
    roman: str | None = None
    pos: str | None = None
    etymology: str | None = None
    gloss_hint: str | None = None
    level: str
    tier: str = "A"
    source: str
    confidence_category: str
    review_status: str


class MwePhraseRecord(BaseModel):
    """One multiword expression record providing boundary evidence."""

    source_phrase: str
    norm_phrase: str
    token_count: int
    boundary_pattern: list[str]
    roman_hint: str | None = None
    evidence_type: str
    provenance: str
    verification_level: str


class DetailedCoverageStats(BaseModel):
    """Aggregate coverage report separating surface, usable, morphological & tier hits."""

    total_tokens: int
    unique_tokens: int
    surface_covered_tokens: int
    surface_covered_unique: int
    tier_a_tokens: int = 0
    tier_b_tokens: int = 0
    usable_pronunciation_tokens: int
    usable_pronunciation_unique: int
    morph_covered_tokens: int = 0
    ambiguous_tokens: int
    ambiguous_unique: int
    unknown_tokens: int
    unknown_unique: int
    surface_token_coverage: float
    usable_token_coverage: float
    unique_coverage: float


class LexicalStore:
    """Thread-safe local SQLite store for L1 + L2 entries, MWE phrases, and isolated L3 cache."""

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self._db_path = str(db_path)
        self._lock = threading.RLock()
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA_SQL)
        self._migrate_tier_column()

    def _migrate_tier_column(self) -> None:
        cols = {row[1] for row in self._conn.execute("PRAGMA table_info(lex_entries)").fetchall()}
        if "tier" not in cols:
            self._conn.execute("ALTER TABLE lex_entries ADD COLUMN tier TEXT NOT NULL DEFAULT 'A'")
            self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def count_entries(self, level: str | None = None, *, tier: str | None = None) -> int:
        clauses: list[str] = []
        params: list[str] = []
        if level is not None:
            clauses.append("level = ?")
            params.append(level)
        if tier is not None:
            clauses.append("tier = ?")
            params.append(tier)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        row = self._conn.execute(f"SELECT COUNT(*) FROM lex_entries{where}", params).fetchone()
        return int(row[0])

    def count_mwe_phrases(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) FROM mwe_phrases").fetchone()
        return int(row[0])

    def set_meta(self, key: str, value: str) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO lex_meta(key, value) VALUES (?, ?)", (key, value)
        )
        self._conn.commit()

    def get_meta(self, key: str) -> str | None:
        row = self._conn.execute("SELECT value FROM lex_meta WHERE key = ?", (key,)).fetchone()
        return str(row[0]) if row else None

    def load_seed_json(self, seed_path: Path) -> int:
        """Load curated L1 seed JSON (idempotent per level='L1')."""
        data = json.loads(seed_path.read_text(encoding="utf-8"))
        self._conn.execute("DELETE FROM lex_entries WHERE level = 'L1'")
        rows: list[tuple[Any, ...]] = []
        for entry in data.get("entries", []):
            urdu = str(entry["urdu"])
            lkey = normalise_lookup_key(entry.get("lookup_key") or urdu)
            for r in entry.get("readings", []):
                rows.append(
                    (
                        urdu,
                        lkey,
                        str(r["vocalised_urdu"]),
                        str(r.get("vocalised_urdu")),
                        r.get("devanagari"),
                        r.get("roman"),
                        r.get("pos"),
                        r.get("etymology"),
                        r.get("gloss_hint"),
                        "L1",
                        "A",
                        str(r.get("source", "harf_seed_m4")),
                        "curated_seed",
                        str(r.get("verification_status", "development_seed")),
                        "[]",
                    )
                )
        self._conn.executemany(
            """
            INSERT INTO lex_entries(
                urdu, lookup_key, vocalised_urdu, phonemic_reading,
                devanagari, roman, pos, etymology, gloss_hint,
                level, tier, source, confidence_category, review_status, variants_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        for pair in data.get("compounds", []):
            if len(pair) == 2:
                self._conn.execute(
                    "INSERT OR IGNORE INTO lex_compounds(left_key, right_key, source) "
                    "VALUES (?, ?, ?)",
                    (
                        normalise_lookup_key(str(pair[0])),
                        normalise_lookup_key(str(pair[1])),
                        "harf_seed_m4",
                    ),
                )
        self._conn.commit()
        return len(rows)

    def insert_l2_rows(
        self,
        rows: list[tuple[Any, ...]],
        *,
        source_name: str,
        tier: str = "A",
    ) -> int:
        """Replace L2 rows atomically with validated open-lexicon entries."""
        self._conn.execute(
            "DELETE FROM lex_entries WHERE level = 'L2' AND source = ?", (source_name,)
        )
        full_rows: list[tuple[Any, ...]] = []
        for r in rows:
            if len(r) == 14:
                # Backward-compatible 14-tuple without explicit tier
                full_rows.append((*r[:10], tier, *r[10:]))
            else:
                full_rows.append(r)
        self._conn.executemany(
            """
            INSERT INTO lex_entries(
                urdu, lookup_key, vocalised_urdu, phonemic_reading,
                devanagari, roman, pos, etymology, gloss_hint,
                level, tier, source, confidence_category, review_status, variants_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            full_rows,
        )
        self._conn.commit()
        return len(full_rows)

    def replace_mwe_phrases(self, records: list[MwePhraseRecord], *, provenance: str) -> int:
        """Replace MWE phrase records for a given provenance atomically."""
        self._conn.execute("DELETE FROM mwe_phrases WHERE provenance = ?", (provenance,))
        rows = [
            (
                rec.norm_phrase,
                rec.source_phrase,
                rec.token_count,
                json.dumps(rec.boundary_pattern),
                rec.roman_hint,
                rec.evidence_type,
                rec.provenance,
                rec.verification_level,
            )
            for rec in records
        ]
        self._conn.executemany(
            """
            INSERT INTO mwe_phrases(
                norm_phrase, source_phrase, token_count, boundary_pattern_json,
                roman_hint, evidence_type, provenance, verification_level
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        self._conn.commit()
        return len(rows)

    def lookup_mwe(self, norm_phrase: str) -> list[MwePhraseRecord]:
        rows = self._conn.execute(
            "SELECT * FROM mwe_phrases WHERE norm_phrase = ?", (norm_phrase,)
        ).fetchall()
        return [
            MwePhraseRecord(
                source_phrase=str(r["source_phrase"]),
                norm_phrase=str(r["norm_phrase"]),
                token_count=int(r["token_count"]),
                boundary_pattern=json.loads(r["boundary_pattern_json"]),
                roman_hint=r["roman_hint"],
                evidence_type=str(r["evidence_type"]),
                provenance=str(r["provenance"]),
                verification_level=str(r["verification_level"]),
            )
            for r in rows
        ]

    def lookup(
        self,
        surface: str,
        *,
        prefer_l1: bool = True,
        allowed_tiers: tuple[str, ...] = ("A", "B"),
    ) -> list[StoredReading]:
        """Fetch matching readings ordered L1 -> Tier A -> Tier B, preserving homographs."""
        lkey = normalise_lookup_key(surface)
        placeholders = ",".join("?" for _ in allowed_tiers)
        rows = self._conn.execute(
            f"""
            SELECT * FROM lex_entries
            WHERE (urdu = ? OR lookup_key = ?) AND tier IN ({placeholders})
            ORDER BY
                CASE WHEN level = 'L1' THEN 0 ELSE 1 END,
                CASE WHEN tier = 'A' THEN 0 WHEN tier = 'B' THEN 1 ELSE 2 END,
                id ASC
            """,
            (surface, lkey, *allowed_tiers),
        ).fetchall()
        results: list[StoredReading] = []
        seen_sig: set[tuple[str, str | None, str | None]] = set()
        for row in rows:
            sig = (str(row["vocalised_urdu"]), row["roman"], row["devanagari"])
            if prefer_l1 and sig in seen_sig:
                continue
            seen_sig.add(sig)
            results.append(
                StoredReading(
                    reading_id=f"{row['level'].lower()}_{row['id']}",
                    urdu=str(row["urdu"]),
                    lookup_key=str(row["lookup_key"]),
                    vocalised_urdu=str(row["vocalised_urdu"]),
                    phonemic_reading=row["phonemic_reading"],
                    devanagari=row["devanagari"],
                    roman=row["roman"],
                    pos=row["pos"],
                    etymology=row["etymology"],
                    gloss_hint=row["gloss_hint"],
                    level=str(row["level"]),
                    tier=str(row["tier"]),
                    source=str(row["source"]),
                    confidence_category=str(row["confidence_category"]),
                    review_status=str(row["review_status"]),
                )
            )
        return results

    def has_lemma(self, stem: str) -> bool:
        """Fast check whether a normalised stem exists as a Tier A/B lexical entry."""
        lkey = normalise_lookup_key(stem)
        row = self._conn.execute(
            "SELECT 1 FROM lex_entries WHERE lookup_key = ? AND tier IN ('A', 'B') LIMIT 1",
            (lkey,),
        ).fetchone()
        return row is not None

    def is_known_compound(self, left_surface: str, right_surface: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM lex_compounds WHERE left_key = ? AND right_key = ?",
            (normalise_lookup_key(left_surface), normalise_lookup_key(right_surface)),
        ).fetchone()
        return row is not None

    def get_l3_cache(self, surface: str) -> dict[str, Any] | None:
        """Backward-compatible L3 reader checking v2 candidates first, then legacy table.

        NOTE: `unknown_resolver.py` uses `get_l3_decision()` / `get_l3_candidates()`
        strictly and never silently reuses legacy surface-only rows.
        """
        lkey = normalise_lookup_key(surface)
        v2 = self._conn.execute(
            """
            SELECT * FROM l3_candidate_cache
            WHERE lookup_key = ? AND validation_status = 'valid'
              AND review_status != 'legacy_unverified'
            ORDER BY id DESC LIMIT 1
            """,
            (lkey,),
        ).fetchone()
        if v2:
            return dict(v2)
        row = self._conn.execute(
            "SELECT * FROM l3_fallback_cache WHERE lookup_key = ?", (lkey,)
        ).fetchone()
        return dict(row) if row else None

    def put_l3_cache(
        self,
        *,
        surface: str,
        vocalised_urdu: str,
        phonemic_reading: str,
        devanagari: str | None,
        roman: str | None,
        model_id: str,
        validation_status: str,
        created_at: str,
    ) -> None:
        """Legacy surface-only L3 cache writer (deprecated; use `put_l3_candidate`)."""
        lkey = normalise_lookup_key(surface)
        self._conn.execute(
            """
            INSERT OR REPLACE INTO l3_fallback_cache(
                lookup_key, surface_form, vocalised_urdu, phonemic_reading,
                devanagari, roman, model_id, validation_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                lkey,
                surface,
                vocalised_urdu,
                phonemic_reading,
                devanagari,
                roman,
                model_id,
                validation_status,
                created_at,
            ),
        )
        self._conn.commit()

    def count_legacy_l3_cache(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) FROM l3_fallback_cache").fetchone()
        return int(row[0])

    def put_l3_candidate(
        self,
        *,
        surface: str,
        vocalised_urdu: str,
        phonemic_reading: str,
        devanagari: str | None,
        roman: str | None,
        model_id: str,
        validation_status: str,
        created_at: str,
        normalisation_version: str = L3_NORMALISATION_VERSION,
        schema_version: str = L3_CACHE_SCHEMA_VERSION,
        review_status: str = "unreviewed",
    ) -> None:
        """Store a candidate reading without overwriting distinct valid alternatives."""
        lkey = normalise_lookup_key(surface)
        with self._lock:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO l3_candidate_cache(
                    lookup_key, surface_form, vocalised_urdu, phonemic_reading,
                    devanagari, roman, model_id, normalisation_version, schema_version,
                    validation_status, review_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    lkey,
                    surface,
                    vocalised_urdu,
                    phonemic_reading,
                    devanagari,
                    roman,
                    model_id,
                    normalisation_version,
                    schema_version,
                    validation_status,
                    review_status,
                    created_at,
                ),
            )
            self._conn.commit()

    def get_l3_candidates(
        self,
        surface: str,
        *,
        normalisation_version: str = L3_NORMALISATION_VERSION,
        schema_version: str = L3_CACHE_SCHEMA_VERSION,
        include_legacy_unverified: bool = False,
    ) -> list[dict[str, Any]]:
        """Retrieve all stored candidate readings matching the active schema/norm versions."""
        lkey = normalise_lookup_key(surface)
        clause = "" if include_legacy_unverified else "AND review_status != 'legacy_unverified'"
        rows = self._conn.execute(
            f"""
            SELECT * FROM l3_candidate_cache
            WHERE lookup_key = ?
              AND normalisation_version = ?
              AND schema_version = ?
              AND validation_status = 'valid'
              {clause}
            ORDER BY id ASC
            """,
            (lkey, normalisation_version, schema_version),
        ).fetchall()
        return [dict(r) for r in rows]

    def put_l3_decision(
        self,
        *,
        context_fingerprint: str,
        token_position: int,
        surface: str,
        model_id: str,
        prompt_version: str,
        selected_vocalised_urdu: str,
        selected_devanagari: str | None,
        selected_roman: str | None,
        created_at: str,
        normalisation_version: str = L3_NORMALISATION_VERSION,
        review_status: str = "unreviewed",
    ) -> None:
        """Persist a context-scoped reading decision keyed by SHA-256 context fingerprint."""
        lkey = normalise_lookup_key(surface)
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO l3_decision_cache(
                    context_fingerprint, token_position, lookup_key, model_id, prompt_version,
                    normalisation_version, selected_vocalised_urdu, selected_devanagari,
                    selected_roman, review_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    context_fingerprint,
                    token_position,
                    lkey,
                    model_id,
                    prompt_version,
                    normalisation_version,
                    selected_vocalised_urdu,
                    selected_devanagari,
                    selected_roman,
                    review_status,
                    created_at,
                ),
            )
            self._conn.commit()

    def get_l3_decision(
        self,
        *,
        context_fingerprint: str,
        token_position: int,
        surface: str,
        model_id: str,
        prompt_version: str,
        normalisation_version: str = L3_NORMALISATION_VERSION,
    ) -> dict[str, Any] | None:
        """Look up a previously cached decision for an exact context fingerprint & token slot."""
        lkey = normalise_lookup_key(surface)
        row = self._conn.execute(
            """
            SELECT * FROM l3_decision_cache
            WHERE context_fingerprint = ?
              AND token_position = ?
              AND lookup_key = ?
              AND model_id = ?
              AND prompt_version = ?
              AND normalisation_version = ?
            """,
            (
                context_fingerprint,
                token_position,
                lkey,
                model_id,
                prompt_version,
                normalisation_version,
            ),
        ).fetchone()
        return dict(row) if row else None

    def migrate_legacy_l3_to_candidates(self) -> int:
        """Non-destructively copy legacy surface-only rows as `legacy_unverified` candidates."""
        legacy_rows = self._conn.execute("SELECT * FROM l3_fallback_cache").fetchall()
        migrated = 0
        for row in legacy_rows:
            cur = self._conn.execute(
                """
                INSERT OR IGNORE INTO l3_candidate_cache(
                    lookup_key, surface_form, vocalised_urdu, phonemic_reading,
                    devanagari, roman, model_id, normalisation_version, schema_version,
                    validation_status, review_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'legacy_v0', 'v1', ?, 'legacy_unverified', ?)
                """,
                (
                    row["lookup_key"],
                    row["surface_form"],
                    row["vocalised_urdu"],
                    row["phonemic_reading"],
                    row["devanagari"],
                    row["roman"],
                    row["model_id"],
                    row["validation_status"],
                    row["created_at"],
                ),
            )
            migrated += int(cur.rowcount or 0)
        self._conn.commit()
        return migrated

    def measure_coverage(
        self,
        lines: list[str],
        *,
        include_morph: bool = False,
    ) -> DetailedCoverageStats:
        """Compute aggregate coverage stats without leaking private text."""
        from app.linguistics.morphology import analyse_morphological_candidates

        counts: Counter[str] = Counter()
        for idx, line in enumerate(lines, start=1):
            for tok in tokenise_misra(line, f"c{idx}"):
                if tok.is_punctuation:
                    continue
                counts[tok.lookup_key] += 1

        total_tok = sum(counts.values())
        uniq_tok = len(counts)
        surf_tok = surf_uniq = usable_tok = usable_uniq = 0
        tier_a_tok = tier_b_tok = morph_tok = 0
        amb_tok = amb_uniq = unk_tok = unk_uniq = 0

        for key, freq in counts.items():
            readings = self.lookup(key, allowed_tiers=("A", "B"))
            if not readings:
                if include_morph and analyse_morphological_candidates(key, self):
                    morph_tok += freq
                unk_tok += freq
                unk_uniq += 1
                continue
            surf_tok += freq
            surf_uniq += 1
            if any(r.tier == "A" for r in readings):
                tier_a_tok += freq
            else:
                tier_b_tok += freq
            usable = [
                r
                for r in readings
                if (r.roman and r.roman.strip())
                or (r.phonemic_reading and r.phonemic_reading.strip())
                or (r.vocalised_urdu and r.vocalised_urdu.strip())
            ]
            if usable:
                usable_tok += freq
                usable_uniq += 1
            if len(readings) > 1:
                amb_tok += freq
                amb_uniq += 1

        return DetailedCoverageStats(
            total_tokens=total_tok,
            unique_tokens=uniq_tok,
            surface_covered_tokens=surf_tok,
            surface_covered_unique=surf_uniq,
            tier_a_tokens=tier_a_tok,
            tier_b_tokens=tier_b_tok,
            usable_pronunciation_tokens=usable_tok,
            usable_pronunciation_unique=usable_uniq,
            morph_covered_tokens=morph_tok,
            ambiguous_tokens=amb_tok,
            ambiguous_unique=amb_uniq,
            unknown_tokens=unk_tok,
            unknown_unique=unk_uniq,
            surface_token_coverage=round(surf_tok / total_tok, 4) if total_tok else 0.0,
            usable_token_coverage=round(usable_tok / total_tok, 4) if total_tok else 0.0,
            unique_coverage=round(surf_uniq / uniq_tok, 4) if uniq_tok else 0.0,
        )
