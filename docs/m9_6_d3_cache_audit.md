# M9.6-D3 — Contextual Cache Audit (`l3_fallback_cache`)

> **Scope**: Read-only code inspection of `backend/app/engine/unknown_resolver.py` and `backend/app/linguistics/lexical_store.py`, verified with an isolated in-memory synthetic test (`test_05_multiple_readings_same_source_token_and_surface_cache_collision` in `evaluation/tests/test_m9_6_d3_integrity.py`). **No production cache changes made.**

## 1. Verified Schema & Lookup Behaviour

From `backend/app/linguistics/lexical_store.py`:

```sql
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
```

- **Keying**: `lookup_key = normalise_lookup_key(surface)` — **surface-only, zero context, zero position, zero line ID**.
- **Single-reading constraint**: `PRIMARY KEY (lookup_key)` with `INSERT OR REPLACE` means storing a second reading for the same surface **silently overwrites** the first.
- **No review/approval column**: stores `validation_status` (`valid` = skeleton/script valid only), never `review_status` or `human_approved`.
- **Current production DB row count**: `83` rows (strictly isolated from `lex_entries` L1/L2).

## 2. Synthetic Same-Line Collision Test (`ہوا` × 2)

Input (author-created synthetic line): two occurrences of `ہوا` in one line requiring distinct readings (`havā` / `huā`).
- Writing one reading into `l3_fallback_cache` causes `store.get_l3_cache(...)` to return the **exact same single cached reading** for both token positions (`cache_returns_identical_reading_for_both = True`, `can_store_two_readings_for_same_surface = False`).
- **Mitigation currently in place**: Known homographs like `ہوا` reside in `L1`/`L2`, so `unknown_resolver.py` (which runs on **OOV tokens only**) normally does not touch them. **Risk**: If an *unknown* homograph ever hits L3 once, its first guessed reading becomes permanently cached for every future occurrence regardless of context!

## 3. Recommended Redesign (Future Milestone — Not Implemented)

1. **Candidate-list caching** instead of single-reading `PRIMARY KEY (lookup_key)` (key by `(lookup_key, vocalised_urdu, roman, devanagari)` so multiple valid readings coexist).
2. **Context-specific decision cache** (optional, keyed by `(context_hash, token_span, model_id, prompt_version)` — separate from lexical candidates!).
3. **Immutable source-position ownership** (key runtime decisions by `(line_id, token_id)`, never bare surface form).
4. **Explicit provenance & approval fields** (`review_status`, `approved_by`, `cache_schema_version`).
5. **Versioned invalidation** (`renderer_version` / `prompt_version` column) so stale guesses cannot silently survive engine upgrades.
