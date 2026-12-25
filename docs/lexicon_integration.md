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

## 3. Conclusion & M5 Action
- An 82-word seed hits only **33.85%** of tokens (**10.88%** unique) on unseen classical poetry.
- For **M5**, import a filtered, attribution-compliant subset of **`qmmughal/urdu-open-lexicon`** (`CC BY-SA 4.0`, Kaikki/Wiktionary provenance, ~190k rows) — keeping raw downloads in gitignored `data/raw/` — and supplement with `Kaikki.org` Urdu etymology/IPA where helpful.
