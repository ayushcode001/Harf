# Rekhta Three-Script Corpus Audit (M9.6-D1)

> **Privacy & Status Notice**: This public document contains **aggregate statistics only**. No extracted Urdu, Devanagari, or Roman verses, lexical lists, or poem excerpts are reproduced here. All raw and derived corpus artifacts remain gitignored under `data/private/rekhta_review/` and `data/private/rekhta_analysis/`. All `1,766` source lines remain `review_status: pending`, `api_permitted: false`, and `split: unassigned`. **API spend: `₹0.00` (100% offline).** `data/private/Harf_Reference/scan_04.png` was never accessed.

## 1. Structural Inventory

Run command (reproducible offline):

```powershell
.venv\Scripts\python.exe scripts\audit_rekhta_corpus.py
```

| Metric | Value | Notes |
| --- | ---: | --- |
| Total ghazals (`unique poem_id`) | `144` (`144`) | All directories contain `lines.jsonl`, `review.tsv`, `manifest.json` |
| Total couplets (`unique couplet_id`) | `883` (`883`) | Even two-line couplet structure verified on all poems |
| Total aligned lines (`unique line_id`) | `1,766` (`1,766`) | `0` duplicate `line_id` |
| Distinct poets (inferred from `poem_id`) | `3` | Irfan Siddiqi (`138`), Shakeb Jalali (`5`), Ahmad Mushtaq (`1`) |
| **Blank `poet_slug` metadata defect** | `5` poems | All 5 Shakeb Jalali ghazals have empty `poet_slug` in raw `lines.jsonl` (source files preserved unchanged; inferred audit-only) |
| Duplicate Urdu lines | `37` | Includes intentional radīf/refrain repetition as well as duplicate poems |
| Duplicate complete couplets | `15` | Driven by duplicate/near-duplicate poems below |
| Exact duplicate poems | `1` | Same Urdu line set appears under two poem IDs |
| Near-duplicate poem pairs (Jaccard ≥ 0.50) | `2` | `0.7143` and `0.7500` (merged into same split cluster during planning) |
| Poems with repeated 2-word radīf (≥ 3 odd lines) | `111` | Distinguishes poetic structure from accidental duplication |
| Missing/empty script lines | `0` / `0` | All 3 scripts present on every line |
| Control-character / script-contamination lines | `0` / `0` | Zero U+200B–U+200F/BOM or cross-script leakage |
| Unexpected Urdu codepoints | `0` | Clean Perso-Arabic script range |
| Invalid source URLs (offline structure check) | `0` | All match `https://(www.)rekhta.org/ghazals/...` |
| Source line ordering errors | `0` | Monotonic `(source_pair, source_line)` verified |
| Bundle consistency issues (`jsonl`/`tsv`/`manifest`) | `0` | Exact row-count parity |
| Extraction-flagged lines | `2` | Queued in `07_suspected_reference_inconsistencies.tsv` |
| `review_status` = `pending` | `1,766 / 1,766` | Unchanged |
| `api_permitted` = `False` | `1,766 / 1,766` | Unchanged |
| `split` = `unassigned` | `1,766 / 1,766` | Unchanged |

## 2. Vocabulary & Read-Only Lexical Coverage

Evaluated strictly read-only against `local_cache/lexicon.sqlite3` (`?mode=ro`, `lex_entries` levels `L1` and `L2` only; **`l3_fallback_cache` never queried**).

| Metric | Value |
| --- | ---: |
| Total Urdu content tokens | `15,302` |
| Unique raw / normalised Urdu words | `2,682` / `2,658` |
| Unique Roman / Devanagari word forms | `2,805` / `2,748` |
| Words per line (mean / median / min / max) | `8.66` / `9.0` / `5` / `17` |
| Hapax legomena (normalised Urdu) | `1,361` (`51.20%` of unique vocab) |
| **L1 curated token coverage** | `5,350 / 15,302` (`34.96%`) |
| **Tier A token coverage** | `11,282 / 15,302` (`73.73%`) |
| **Tier B-only token coverage** | `952 / 15,302` (`6.22%`) |
| **Combined lexical token coverage (`L1 + L2`)** | **`12,234 / 15,302` (`79.95%`)** |
| Morphologically reachable tokens | `634` (`+4.14%`) |
| **Combined + morphology token reach** | **`84.09%`** |
| Unknown tokens / unique forms (post-morph) | `2,434` / `1,021` |
| Tokens with multiple existing lexical candidates | `6,764` (`44.20%` of all tokens) |
| Unique vocabulary coverage (`L1` / combined) | `80/2,658` (`3.01%`) / `1,404/2,658` (`52.82%`) |

### Vocabulary Growth

| Ghazals | Unique Normalised Urdu |
| ---: | ---: |
| `1` | `140` |
| `5` | `311` |
| `10` | `497` |
| `25` | `943` |
| `50` | `1,456` |
| `75` | `1,901` |
| `100` | `2,214` |
| `125` | `2,472` |
| `144` | `2,658` |

### Theoretical Unknown-Word Coverage Projections (Planning Only)

No words were added to the production lexicon. Projections quantify potential upper-bound coverage gain if the highest-frequency unknown forms received verified candidate readings:

| Top-K Unknown Forms | Added Tokens | Projected Lexical % | Projected Lexical + Morph % |
| --- | ---: | ---: | ---: |
| Top `25` | `558` | `83.60%` | `87.74%` |
| Top `50` | `801` | `85.18%` | `89.33%` |
| Top `100` | `1,095` | `87.11%` | `91.25%` |
| Top `250` | `1,538` | `90.00%` | `94.14%` |
| Top `500` | `1,913` | `92.45%` | `96.60%` |

## 3. Izāfat, Connectors & Reference Orthographic Conventions

| Connector / Pattern | Count | Notes |
| --- | ---: | --- |
| Roman `-e-` / Devanagari `-ए-` | `543` / `543` | Exact total parity |
| Roman `-o-` / Devanagari `-ओ-` | `84` / `84` | Exact total parity |
| Roman / Devanagari compound hyphens | `245` / `241` | 4-hyphen gap flagged for manual inspection |
| Explicit word-final Urdu Izāfat (`ۂ`/`ۂ`/`هٔ`/trailing zer) | `59` | All `59` are silent-he hamza forms (`U+06C2`/`U+06C1 U+0654`/`U+0647 U+0654`) |
| Vowel-final Izāfat candidate tokens | `85` | Includes non-Izāfat vowel-final words; requires review |
| Persian plural `ہائے` tokens | `1` | Low representation in this corpus |
| Single-Izāfat / chained-Izāfat lines | `427` / `41` | `0` lines with ≥ 3 chained `-e-` |
| Mixed Izāfat + Atf lines / multi-connector lines | `33` / `175` | Rich multi-boundary evidence |
| Postpositions immediately following an Izāfat noun pair | `154` | Useful grammatical boundary context |
| Cross-script connector disagreement lines | `8` | Isolated in `06_cross_script_disagreements.tsv` |

### Notable Editorial Convention Differences vs. Harf Provisional Standard

- **Retroflexes**: Reference Roman uses uppercase `T` (`242`) and `D` (`70`); `ṭ`/`ḍ`/`ṛ`/`R` are all `0`. Harf canonical standard uses `ṭ`/`ḍ`/`ṛ`.
- **Long vowels**: Reference Roman mixes macrons (`ā`: `4,130`, `ī`: `2,238`, `ū`: `317`) with doubled ASCII vowels (`aa`: `838`, `ii`: `93`, `uu`: `239`). Global replacement is prohibited.
- **Consonants & diacritics**: `ḳh` (`419`) coexists with plain `kh` (`298`); `ġh` (`105`), `sh` (`582`), `ñ` (`2,151`), `x` (`0`), `ś` (`0`), ASCII `'` (`114`), curly quotes (`7`), hiatus dots (`380`).
- **Devanagari**: nuqta (`1,701`), chandrabindu (`640`), anusvara (`1,728`), halant (`1,052`).

## 4. Homograph Probe Words (Aggregate Counts Only)

From structurally aligned `1:1` token pairs (never unreviewed truth):

| Probe | Aligned Occ. | Distinct Target Pairs | Distinct Canon Roman | Distinct Deva | Existing Lex Candidates |
| --- | ---: | ---: | ---: | ---: | ---: |
| `میں` | `507` | `2` | `2` | `2` | `5` |
| `ہوا` | `107` | `2` | `2` | `2` | `4` |
| `اور` | `68` | `1` | `1` | `1` | `2` |
| `مرے` | `49` | `1` | `1` | `1` | `3` |
| `اسے` | `25` | `2` | `2` | `2` | `4` |
| `تری` | `18` | `1` | `1` | `1` | `3` |
| `کہیں` | `17` | `1` | `1` | `1` | `4` |
| `کھلے` | `5` | `2` | `2` | `2` | `2` |
| `علم` | `1` | `1` | `1` | `1` | `4` |

Across the entire aligned corpus, `144` normalised Urdu keys exhibited >1 distinct `(Roman, Devanagari)` target pair (`143` pronunciation/reference variation, `1` orthographic/Roman convention only).

## 5. Private Review Artifacts Produced

Under gitignored `data/private/rekhta_analysis/review/` (Excel-compatible UTF-8-BOM, formula-safe, all rows pre-set `approval_status=pending`, `external_api_permission=false`):

- `00_prioritised_review_queue_100.tsv` (`100` items)
- `01_corpus_summary.tsv`
- `02_high_freq_unknown_words.tsv`
- `03_possible_homographs.tsv`
- `04_izafat_candidates.tsv`
- `05_negative_izafat_candidates.tsv` (explicitly marked `requires_manual_review`)
- `06_cross_script_disagreements.tsv`
- `07_suspected_reference_inconsistencies.tsv`
- `08_alignment_failures.tsv`

## 6. Key Limitations

1. **Author skew**: `138 / 144` (`95.8%`) ghazals belong to one poet (Irfan Siddiqi). Cross-era classical diversity (e.g. Mir, Ghalib, Dagh) is not represented here.
2. **Unverified reference status**: Zero records are human-approved or API-permitted. Reference readings are *unreviewed third-party editorial forms* exhibiting mixed `T`/`D` and `ā`/`aa` conventions.
3. **Metadata defect**: `5` Shakeb Jalali ghazals have blank `poet_slug` in raw JSONL files (flagged, never silently altered).
4. **Duplicate poems**: `1` exact duplicate poem and `2` near-duplicate poem pairs require cluster-level grouping during splitting (`3` merges applied in `proposed_splits.json`).
5. **Low Persian-plural representation**: Only `1` `ہائے` token appears in this corpus.
