# M9.6-D3 — Production Lexicon Integrity Audit

> **Privacy & Status Notice**: Strictly offline (`₹0.00` API spend), read-only SQLite URI (`?mode=ro`). Production DB (`local_cache/lexicon.sqlite3`) was **never modified**. `l3_fallback_cache` (`83` rows) was counted and never used for lexical coverage. Aggregate statistics and single dictionary-word diagnostics only; zero private poetry excerpts.

## 1. Verified Production Lexical Inventory (Reconciled)

| Level / Tier | Rows | Unique Urdu | Unique Lookup Keys | Complete Both | Missing Roman | Missing Deva | Requires Runtime Render | Genuinely Unusable | Missing Etymology |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`L1_Tier_A`** | `110` | `91` | `91` | `110` | `0` | `0` | `0` | `0` | `0` |
| **`L2_Tier_A`** | `8,513` | `7,874` | `7,871` | `7,932` | `9` | `572` | `581` | `5` | `3,008` |
| **`L2_Tier_B`** | `5,201` | `4,832` | `4,832` | `0` | `0` | `5,201` | `5,201` | `0` | `4,942` |
| **Total** | **`13,824`** | — | — | **`8,042`** | **`9`** | **`5,773`** | **`5,782`** | **`5`** | **`7,950`** |

Additional DB tables: `mwe_phrases = 215`, `l3_fallback_cache = 83` (isolated, unused). Zero whitespace-only fields, zero missing `vocalised_urdu` / `phonemic_reading` / `source` / `pos`, zero duplicate signatures within buckets, zero invalid script chars across all `13,824` rows.

Reconciliation note: historical M6 figure `13,811` grew to **`13,824`** after M9.5 added `13` curated single-word `L1` homograph/poetic entries (`97 + 13 = 110`).

## 2. Root Cause of Empty Tier B Devanagari Fields

Trace verified end-to-end:
`raw parquet (qmmughal/urdu-open-lexicon)` → `scripts/import_lexicon.py:222 (tier = "A" if deva else "B")` → `SQLite lex_entries (devanagari = NULL)` → `candidates.py:66 (phonemic_reading = r.vocalised_urdu)` → `renderers.py:57-60 (_select_candidate_text calls render_vocalised_token(cand.phonemic_reading))`.

- **Finding**: Empty `devanagari` in `L2 Tier B` (`5,201` rows) is **intentional schema design**, not importer corruption. At runtime, `_select_candidate_text()` deterministically renders Devanagari from `vocalised_urdu`.
- **Same for `L2 Tier A` missing `devanagari` (`572` rows)**: `lexicon` config rows lacking upstream Devanagari were inserted with `tier="A"` (unlike `transliteration` config rows which got `tier="B"`). They still render cleanly at runtime when `vocalised_urdu` is valid.
- **All `5` genuinely unusable runtime entries** are non-word Wiktionary symbols/letters (`۰`, `ع`, `ۓ`, `؃`, `ؠ`). **Zero real Urdu words** in `lex_entries` are unusable at runtime.
- **Real subtle defect to fix later**: `1,714 / 5,773` missing-Deva rows emit a Devanagari **halant** (`्`) under `render_vocalised_token(vocalised_urdu)` (some genuine Perso-Arabic clusters, others potentially over-halanted medial sukuns in non-`-tā`/`-tī`/`-te` stems).

## 3. Targeted Diagnostics (15 Words, Verified Offline)

| Word | Lookup / Tiers | Stored | Runtime Rendering / Finding | Classification |
| --- | --- | ---: | --- | --- |
| `کھلا` | `L2:B` | `2` | `खुला`/`khulā`, `खिला`/`khilā` (rendered cleanly from `کُھلا`/`کِھلا`) | Complete at runtime (empty stored Deva intentional) |
| `کھلے` | `L2:B` | `2` | `खुले`/`khule`, `खिले`/`khile` (rendered cleanly) | Complete at runtime |
| `ہوا` | `L1:A` | `2` | `हवा`/`havā`, `हुआ`/`huā` | Contextual selection challenge |
| `میں` | `L1:A`, `L2:A`, `L2:B` | `4` | `में`/`meñ`, `मैं`/`maiñ`, plus noisy L2:B `मैँ`/`m͠ai` | Selection + noisy L2:B variant (`m͠ai`) |
| `کیا` | `L1:A`, `L2:B` | `3` | `क्या`/`kyā`, `किया`/`kiyā`, plus **bad L2:B `क्या`/`kaun`** | **Verified upstream L2:B defect (`kaun`)** |
| `تو` | `L1:A` | `2` | `तो`/`to`, `तू`/`tū` | Contextual selection challenge |
| `گر` | *(none)* | `0` | Rule fallback `गर`/`gr` | **Missing lexical candidate** |
| `اسے` | `L1:A` | `2` | `उसे`/`use`, `इसे`/`ise` | Contextual selection challenge |
| `کہیں` | `L1:A`, `L2:B` | `4` | `कहें`/`kaheñ`, `कहीं`/`kahīñ`, plus L2:B `कहीँ` duplicates | Selection + duplicate L2:B chandrabindu/nasal |
| `جن` | `L2:A` | `2` | Both stored as **`जिन्न`/`jin(n)`** (`jin` relative pronoun missing!) | **Missing lexical homograph (`jin` vs `jinn`)** |
| `ملال` | *(none)* | `0` | Rule fallback `मलाल`/`mlāl` | **Missing lexical candidate** (rule drops short `a`) |
| `واں` | `L2:A` | `1` | Stored **`-वां`/`-vāñ`** (Wiktionary ordinal suffix `-th`) | **Verified upstream suffix-entry defect (leading `-`)** |
| `رائیگاں` | *(none)* | `0` | Rule fallback **`राईईगाँ`** / `rā.īgāñ` | **Missing lexical entry + verified renderer defect (`ई` doubled!)** |
| `سلاخیں` | *(none)* | `0` | Morph finds stem `سلاخ` (`plural_en`), rule fallback `सलाख़ीँ`/`slāḳhīñ` | Missing lexical entry (morph-reachable!) |
| `گا` | *(none)* | `0` | Rule fallback `गा`/`gā` (all `87` future markers align `2:1` in corpus) | **Missing suffix/particle representation** |
