# M9.6.2 — Production Linguistic Engine Repairs

> **Scope & Status**: Controlled offline production repairs (`₹0.00` API spend). Zero live inference calls, zero production dynamic retrieval, zero frontend redesign, zero modification of original `local_cache/lexicon.sqlite3` in place (replacement DB built cleanly at `local_cache/lexicon_m9_6_2.sqlite3` for validation + rollback safety). `data/private/Harf_Reference/scan_04.png` was never accessed.

## 1. Summary of Verified Production Defects & Repairs

| Area | File(s) Modified | Defect Verified | General Repair Applied |
| --- | --- | --- | --- |
| **Roman nasalisation** | `backend/app/linguistics/roman_normalizer.py`, `scripts/import_lexicon.py` | Wiktionary `U+0360` (`COMBINING DOUBLE TILDE`) survived untouched in `7` rows (`m͠ai`, `h͠ai`, `bha͠ucāl*`) | General regex maps `V\u0360V → VVñ` and `C\u0360V{1,2} → CVñ`, idempotent; flagged in `has_non_canonical_roman()`. |
| **Lexical quarantine** | `scripts/import_lexicon.py` | Non-word symbols/characters (`۰`, `ع`, `ۓ`, `؃`, `ؠ`), leading-hyphen suffixes (`-vāñ`, `-kār`, `-bāz`, etc.), and misaligned Tier B inflection (`کیا`→`kaun`) entered active `allowed_tiers=("A","B")` lookup | Quarantined to `tier='C'` (**zero data deleted**, provenance preserved): `67` total (`43` `character`, `21` `leading_hyphen_suffix`, `1` `symbol`, `1` digit `۰`, `1` `skeleton_mismatch_inflection`). All `125` real Urdu **number words** (`ایک`, `دو`, `سو`, `ہزار`, etc.) were explicitly **preserved** in Tier A! |
| **Curated core L1** | `data/lexicon/seed_urdu_lexicon.json` | Missing core homographs/words (`جن` relative `jin`, `واں` standalone `vāñ`, `گر` `gar`/`gir`, `ملال`, `رائیگاں`, `گا`/`گی`/`گے`) | Added `10` standard dictionary readings (`110 → 120` `L1` readings; zero private verses). Retained `jinn`/`जिन्न` alongside `jin`/`जिन`. |
| **Renderer `ئی` bug** | `backend/app/linguistics/renderer.py` | `ch in {"ئ", "\u0654"}` peeked at following `ی` to emit `"ई"` while advancing only `i += 1`, emitting **double `ईई`** (`رائیگاں`→`राईईगाँ`, `آئینے`→`आईईने`, `کوئی`→`कोईई`, `گئی`→`गईई`, `نئی`→`नईई`) | Advance `i += 2` when consuming hamza-carrier + following yeh (`ئی` → single `ई` / `.ī`). |
| **Renderer native halants & initial `ا`** | `backend/app/linguistics/renderer.py` | Native Urdu infinitives/participles emitted medial halants (`کَرْنے`→`कर्ने`, `تُھوکْنی`→`थूक्नी`); bare initial `ا` + short vowel doubled `अ` (`اَسْماء`→`अअस्मा`) | Extended native stem list with `("نا", "نی", "نے", "نیں", "نوں")` (Perso-Arabic clusters `فَصْل`/`ہِجْر`/`عُمْر`/`زُلْف`/`عِشْق` untouched); skip dummy word-initial `ا` before explicit short vowel. |
| **Safe morphology (flagged)** | `backend/app/linguistics/candidates.py`, `backend/app/config.py` | Lemma-backed morphology was analysed for coverage only, never wired as fallback candidates | Added `enable_morph: bool = False` (config flag `enable_morph_candidates: bool = False`) generating provenance-tagged `morph:` candidates (`سلاخیں` → `salāḳheñ` / `सलाख़ें` with nuqta preserved!). |
| **Safe canonical dedupe** | `backend/app/linguistics/candidates.py` | Equivalent variants duplicated selector slots | Optional `dedupe_canonical_roman: bool = False` merges only identical `(canon_roman_lower, deva)` while appending `;merged=...` provenance. |
| **Isolated replacement DB** | `scripts/import_lexicon.py` | No `--out-db` path support | Added `--out-db` and `--report-path` CLI args; built `local_cache/lexicon_m9_6_2.sqlite3` without touching `local_cache/lexicon.sqlite3`. |

## 2. Lexical Inventory: Before vs. After (Rollback Preserved)

| Metric | Original DB (`lexicon.sqlite3`) | Replacement DB (`lexicon_m9_6_2.sqlite3`) |
| --- | ---: | ---: |
| Total rows | `13,824` | `13,871` |
| `L1` (curated seed) | `110` | **`120`** (`+10`) |
| `L2 Tier A` | `8,513` | `8,447` (`249` translit + `8,198` lexicon) |
| `L2 Tier B` *(runtime render)* | `5,201` | `5,237` |
| `L2 Tier C` *(quarantined)* | `0` | **`67`** |
| `mwe_phrases` | `215` | `215` |
| Original DB modified in place? | **No** (rollback intact) | Isolated path |

## 3. Feature Flags & Defaults

- **Enabled by default**: Roman `U+0360` normalisation, `ئی` single-vowel renderer fix, native `-nā`/`-nī`/`-ne` halant suppression, word-initial bare `ا` fix, curated `120`-entry `L1` seed, context-safe L3 cache schema (`l3_candidate_cache` + `l3_decision_cache`), `Tier C` quarantine in replacement DB importer.
- **Behind flags (default `False`)**: `enable_morph_candidates` (`config.py`), `dedupe_canonical_roman` (`candidates.py`), `enable_prism_boundary`.
- **Not enabled**: production dynamic few-shot retrieval, live inference experiments, replacement DB swap into `lexicon.sqlite3` (swap only when owner chooses to switch `LEXICON_DB_PATH`).

## 4. M9.6.1 Text/Page Orchestration Status

`M9.6.1` was **not** previously executed as a separate milestone. Current `backend/app/api/page.py` already provides `split_poetry_into_chunks()` (`page_chunk_max_lines=2`, `page_chunk_max_chars=600`, `page_chunk_pacing_seconds=0.5`), sequential chunk execution, per-chunk `execution_status`, and partial-failure preservation (`complete`/`partial`/`failed`).
