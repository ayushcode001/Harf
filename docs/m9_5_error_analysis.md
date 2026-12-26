# M9.5 — Ranked Failure Attribution & Root Causes

All counts reflect the 32 human-reviewed poetic lines (+ 1 dedication for layout) in gitignored `data/private/m9_page_review/gold_v1.jsonl` (`R0` baseline vs `R3.1` final). Zero private verse text is included.

## 1. Ranked Root Causes Observed in `R0`
| Rank | Error Category | Scope / Evidence | Root Cause | Fix Applied in M9.5 |
|---:|---|---|---|---|
| 1 | **Devanagari Tier B rendering defects** | ~14 lines (`रह्ती`, `रह्ता`, `बोल्ती`, `चाह्ती`, `टहहर्ती`, `पिहर`, `बैअँ`) | `render_vocalised_token` unconditionally emitted halant for `\u0652` in native Urdu `-tā/-tī/-te` stems; missed aspirate digraphs with stray intervening short vowels (`پِھِر`); treated prevocalic `ی` (`بَیاں`) as diphthong `ai`. | General phonological rules in `backend/app/linguistics/renderer.py` (genuine Perso-Arabic clusters preserved). |
| 2 | **Non-canonical upstream Romanisation** | 13 occurrences (12 unique) | L2 Kaikki/Wiktionary rows leaked `x`, `ś`, `š`, bare `ġ`/`c`, `õ`/`ã`, `ḥ`, `ṅ`, and curly apostrophes. | Idempotent, source-aware `backend/app/linguistics/roman_normalizer.py` wired into `candidates.py` and `renderers.py` (`13 → 0`!). |
| 3 | **Missing single-word poetic homographs** | 6 recurring function/poetic words | L2 lacked classical possessive contractions & homograph partners (only verb/moisture/noun defaults existed). | Added 13 single-word L1 entries in `data/lexicon/seed_urdu_lexicon.json` (`110` total L1, zero phrases/couplets). |
| 4 | **Provider response reliability (`r` array drift)** | 4/17 chunks in `R0`; 4/16 in `R3` | Positional `r` arrays of length 16–19 drifted by ±1–2 items or emitted 1-based `1` for 1-candidate tokens. | Auto-lock 1-candidate tokens locally (`0` `out_of_range_r_index`) + source-addressed `r` dict in `compact_selector.py` (`invalid_r_length`: `4/16 → 0/16`!). |
| 5 | **OCR word-boundary & dot errors** | 2/33 lines (`scan_01_L08`, `scan_03_L07`) | Adjacent split shift (`shift=2`) and single-dot rasm confusion. | Non-destructive advisory detectors in `backend/app/ocr/ocr_review.py` + dedication classifier in `layout.py`. |
| 6 | **Vowel-final Izāfat connector doubling** | Known M8 defect (`VF01`–`VF04`) | Trailing `e`/`ए` remained before `-e-`/`-ए-` when linking vowel-final nouns. | Deduplicated in `renderers.py` (`sadā-e-dil` / `सदा-ए-दिल`). |

## 2. Remaining Errors in `R3.1` (Honest Inventory by Line ID)
- **Devanagari remaining (`8/32`)**: `scan_01_L03`, `scan_01_L04`, `scan_01_L07`, `scan_01_L09`, `scan_01_L10`, `scan_02_L03`, `scan_02_L05`, `scan_03_L05`.
- **Roman remaining (`12/32`)**: `scan_01_L02`, `scan_01_L03`, `scan_01_L04`, `scan_01_L05`, `scan_01_L07`, `scan_01_L09`, `scan_02_L04`, `scan_02_L09`, `scan_02_L10`, `scan_03_L03`, `scan_03_L04`, `scan_03_L05`.
- **Dominant remaining causes**:
  1. Positional `b` array length drift (`2/16` couplets: `scan_01_C02`, `scan_01_C03` — next natural fix: source-addressed `b` dict just like `r`).
  2. Minor L2/L3 spelling differences vs approved editorial style (`'ajab`/`ajab`, `na'e`/`na.e`, `dhuāñ`/`dhūāñ`, `hijr` medial cluster, L3 dropping nuqta or using retroflex `ṭ` on 2 OOV tokens).
  3. Ambiguous 1st-person/adverbial homograph selection (`scan_01_L09`, `scan_01_L10`) and occasional false-positive Izāfat (`scan_01_L04`, `scan_03_L05`).
- **New regressions vs `R0`**:
  - Devanagari (`2`): `scan_01_L03` (transient `invalid_b_length`), `scan_03_L05` (extra Izāfat before final 2-word adverbial).
  - Roman (`2`): `scan_01_L02` (editorial apostrophe `'ajab` vs `ajab`), `scan_01_L03` (transient `invalid_b_length`).
