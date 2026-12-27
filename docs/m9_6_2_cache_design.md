# M9.6.2 — Context-Safe L3 Cache Design

## 1. Problem Fixed

The legacy table `l3_fallback_cache` used `PRIMARY KEY (lookup_key)` (normalised surface form only):
- Two distinct readings of the same word in a single sher (e.g., `ہوا` as `havā` and `huā`) **could not coexist**.
- Writing a second reading **silently overwrote** the first.
- Zero `review_status`, `normalisation_version`, or `schema_version` columns existed.

## 2. Backward-Compatible v2 Schema (`backend/app/linguistics/lexical_store.py`)

Both new tables coexist alongside untouched legacy `l3_fallback_cache`:

1. **`l3_candidate_cache`** (candidate memory — multiple readings per surface):
   - Columns: `id`, `lookup_key`, `surface_form`, `vocalised_urdu`, `phonemic_reading`, `devanagari`, `roman`, `model_id`, `normalisation_version` (`'harf_norm_v1'`), `schema_version` (`'v2'`), `validation_status`, `review_status` (`'unreviewed'`), `created_at`.
   - `UNIQUE(lookup_key, vocalised_urdu, roman, devanagari, normalisation_version, schema_version)` with `INSERT OR IGNORE` → distinct valid readings **never overwrite each other**.
2. **`l3_decision_cache`** (context-scoped reading decisions):
   - `PRIMARY KEY (context_fingerprint, token_position, lookup_key, model_id, prompt_version, normalisation_version)`.
   - `context_fingerprint` = truncated SHA-256 of whitespace-normalised line text (**never stores raw private verses**).
   - Identical surface forms at different `token_position` spans in the same line store and retrieve **independent readings** (`0` collisions verified!).
3. **Non-destructive legacy migration (`migrate_legacy_l3_to_candidates()`)**:
   - Copies legacy `l3_fallback_cache` rows into `l3_candidate_cache` tagged `normalisation_version='legacy_v0'`, `schema_version='v1'`, `review_status='legacy_unverified'`.
   - Active `get_l3_candidates()` excludes `legacy_unverified` by default; original legacy table rows are **never deleted**.
4. **Evaluation isolation (`unknown_resolver.py`)**:
   - `use_cache: bool = True` lets offline/live evaluations explicitly disable cache reuse.
   - Emits explicit diagnostics: `cache_hits`, `decision_cache_hits`, `cache_misses`, `cache_disabled`, `legacy_isolated_count`.
   - Never auto-promotes L3 proposals into trusted `L1`/`L2` entries.

## 3. Verified Synthetic Tests (`backend/tests/test_m9_6_2_repairs.py`)

- Same-line `ہوا` × 2 (`havā` at pos 0, `huā` at pos 1) → `2` candidates retained, **`0` collisions**.
- Legacy migration preserves legacy count, hides `legacy_unverified` from active v2 lookups.
- Cold cache (`cache_misses=1`) → warm cache (`decision_cache_hits=1`) → eval mode `use_cache=False` (`cache_disabled=True`).
- `6`-thread concurrent `put_l3_candidate` writes → `0` errors, all `6` distinct candidates intact.
