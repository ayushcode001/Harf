# Lexicon Integration & Offline Coverage (M4)

## 1. Current Seed Lexicon (`data/lexicon/seed_urdu_lexicon.json`)
- **Entries**: `82` author-curated Urdu words + `8` Persian/classical compound pairs (`harf_seed_m4`, `verification_status: "development_seed"`).
- **Capabilities implemented** (`backend/app/linguistics/lexicon.py`): exact lookup, NFC/Arabic-folded normalised lookup, homograph preservation (never collapsed — e.g., `ہوا → [havā, huā]`, `علم → [ilm, alam]`, `کیا → [kyā, kiyā]`, `میں → [meñ, maiñ]`), compound pair lookup, unknown token reporting, and aggregate coverage metrics.
- **Fairness note**: Contains common words that also appear in `dev_sher.json` (flagged `development_seed`); zero hardcoded couplets; zero words derived from private target references.

## 2. Offline Aggregate Coverage Measurements

| Corpus | Total Tokens | Unique Tokens | Token Coverage | Unique Coverage | Ambiguous (tok/uniq) | Unknown (tok/uniq) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `dev_sher.json` *(dev seed)* | 17 | 17 | `100.00%` (17) | `100.00%` (17) | 4 / 4 | 0 / 0 |
| `dev_probes.json` (16 probes) | 47 | 37 | `80.85%` (38) | `75.68%` (28) | 13 / 8 | 9 / 9 |
| **Private `Harf_Reference`** *(aggregate only)* | **969** | **478** | **`33.85%` (328)** | **`10.88%` (52)** | **83 / 10** | **641 / 426** |

## 3. M5 Expansion Implemented (`qmmughal/urdu-open-lexicon`, CC BY-SA 4.0)
- **Importer**: `scripts/import_lexicon.py` (`uv run --with pyarrow python -X utf8 scripts/import_lexicon.py`).
- **Revision / Size**: `e5aa30a90211fdb46e4ed7145e5a12215b1eedb2`, `3.42 MB` raw parquets (gitignored `data/raw/urdu_open_lexicon/`).
- **SQLite Store** (`local_cache/lexicon.sqlite3`, gitignored): **`8,623` clean readings** (`97` L1 + `8,526` L2); isolated `l3_fallback_cache` table never auto-promotes unverified model proposals.
- **Rejected noise**: `31,579` inflections without Devanagari, `9` script-contaminated Devanagari rows, `28` empty pronunciations, `9,005` duplicates, `2,707` multiword phrases.
- **Private `Harf_Reference` coverage jump (aggregate only)**: token **`33.85%` → `71.52%`** (`328` → `693/969`), unique **`10.88%` → `55.86%`** (`52` → `267/478`), unknown reduced **`641` → `276`** (`426` → `211` unique).
- **Attribution**: Derived from English Wiktionary (via Kaikki.org / `wiktextract`, Ylonen LREC 2022) and Urdu Wiktionary (`urwiktionary`), packaged in `qmmughal/urdu-open-lexicon` under **CC BY-SA 4.0**.

## 4. M6 Tier B Recovery, Morphology & MWE Expansion
- **SQLite Store** (`local_cache/lexicon.sqlite3`, gitignored): **`13,811` readings** (`97` L1 + `8,513` Tier A + `5,201` Tier B vocalised inflections requiring explicit diacritics & length sanity check) + **`215` MWE phrases** (`169` `compound_phrase`, `40` `izafat_phrase`, `6` `atf_phrase`).
- **Private `Harf_Reference` aggregate coverage (M4 → M5 → M6)**:
  - Token coverage: **`33.85%` → `71.52%` → `78.22%`** (`758/969`: `693` Tier A, `65` Tier B, `211` unknown).
  - Unique coverage: **`10.88%` → `55.86%` → `62.34%`** (`298/478`, `180` unique unknown).
  - Lemma-backed morphology hints: **`39` additional tokens** (`797/969 = 82.25%` combined lexical + morph reach).
- **Dev probes (`dev_probes.json`)**: `44/47` tokens (**`93.62%`**), `34/37` unique (**`91.89%`**), `43` Tier A, `1` Tier B, `3` unknown.
- **Known L2 Romanisation caveat**: Raw Wiktionary/Kaikki entries are not fully uniform across Harf's provisional standard (e.g., `خون` carries `xūn` instead of `ḳhūn`, while Devanagari `ख़ून` is correct). Never perform blind global replacement.
