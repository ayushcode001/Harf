"""Three-level SQLite-backed lexical store for Harf (M5).

Levels:
  L1 — Harf curated seed lexicon (`data/lexicon/seed_urdu_lexicon.json`)
  L2 — Open-licensed external lexicon (`qmmughal/urdu-open-lexicon`, CC BY-SA 4.0)
  L3 — Separate unverified contextual fallback cache (never auto-promoted to L1/L2)
"""

from __future__ import annotations

import json
import sqlite3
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
"""


class StoredReading(BaseModel):
    """One lexical reading returned from SQLite with full provenance."""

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
    source: str
    confidence_category: str
    review_status: str


class DetailedCoverageStats(BaseModel):
    """Aggregate coverage report separating surface-form vs usable pronunciation hits."""

    total_tokens: int
    unique_tokens: int
    surface_covered_tokens: int
    surface_covered_unique: int
    usable_pronunciation_tokens: int
    usable_pronunciation_unique: int
    ambiguous_tokens: int
    ambiguous_unique: int
    unknown_tokens: int
    unknown_unique: int
    surface_token_coverage: float
    usable_token_coverage: float
    unique_coverage: float


class LexicalStore:
    """Thread-safe local SQLite store for L1 + L2 entries and isolated L3 cache."""

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA_SQL)

    def close(self) -> None:
        self._conn.close()

    def count_entries(self, level: str | None = None) -> int:
        if level is None:
            row = self._conn.execute("SELECT COUNT(*) FROM lex_entries").fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM lex_entries WHERE level = ?", (level,)
            ).fetchone()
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
                level, source, confidence_category, review_status, variants_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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

    def insert_l2_rows(self, rows: list[tuple[Any, ...]], *, source_name: str) -> int:
        """Replace L2 rows atomically with validated open-lexicon entries."""
        self._conn.execute(
            "DELETE FROM lex_entries WHERE level = 'L2' AND source = ?", (source_name,)
        )
        self._conn.executemany(
            """
            INSERT INTO lex_entries(
                urdu, lookup_key, vocalised_urdu, phonemic_reading,
                devanagari, roman, pos, etymology, gloss_hint,
                level, source, confidence_category, review_status, variants_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        self._conn.commit()
        return len(rows)

    def lookup(self, surface: str, *, prefer_l1: bool = True) -> list[StoredReading]:
        """Fetch matching readings preserving distinct homographs (L1 ordered before L2)."""
        lkey = normalise_lookup_key(surface)
        rows = self._conn.execute(
            """
            SELECT * FROM lex_entries
            WHERE urdu = ? OR lookup_key = ?
            ORDER BY CASE WHEN level = 'L1' THEN 0 ELSE 1 END, id ASC
            """,
            (surface, lkey),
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
                    source=str(row["source"]),
                    confidence_category=str(row["confidence_category"]),
                    review_status=str(row["review_status"]),
                )
            )
        return results

    def is_known_compound(self, left_surface: str, right_surface: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM lex_compounds WHERE left_key = ? AND right_key = ?",
            (normalise_lookup_key(left_surface), normalise_lookup_key(right_surface)),
        ).fetchone()
        return row is not None

    def get_l3_cache(self, surface: str) -> dict[str, Any] | None:
        lkey = normalise_lookup_key(surface)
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

    def measure_coverage(self, lines: list[str]) -> DetailedCoverageStats:
        """Compute aggregate surface vs usable pronunciation coverage (no text exposed)."""
        counts: Counter[str] = Counter()
        for idx, line in enumerate(lines, start=1):
            for tok in tokenise_misra(line, f"c{idx}"):
                if tok.is_punctuation:
                    continue
                counts[tok.lookup_key] += 1

        total_tok = sum(counts.values())
        uniq_tok = len(counts)
        surf_tok = surf_uniq = usable_tok = usable_uniq = amb_tok = amb_uniq = unk_tok = (
            unk_uniq
        ) = 0
        for key, freq in counts.items():
            readings = self.lookup(key)
            if not readings:
                unk_tok += freq
                unk_uniq += 1
                continue
            surf_tok += freq
            surf_uniq += 1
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
            usable_pronunciation_tokens=usable_tok,
            usable_pronunciation_unique=usable_uniq,
            ambiguous_tokens=amb_tok,
            ambiguous_unique=amb_uniq,
            unknown_tokens=unk_tok,
            unknown_unique=unk_uniq,
            surface_token_coverage=round(surf_tok / total_tok, 4) if total_tok else 0.0,
            usable_token_coverage=round(usable_tok / total_tok, 4) if total_tok else 0.0,
            unique_coverage=round(surf_uniq / uniq_tok, 4) if uniq_tok else 0.0,
        )
