# Three-Script Monotonic Alignment Feasibility (M9.6-D1)

> **Privacy & Scope**: Evaluation-only prototype (`evaluation/corpus_alignment.py`). Contains zero LLM calls, zero naive positional `zip()`, zero fabricated probability scores, and zero modification to production transliteration code. Statistics below are aggregate counts over `1,766` lines (`₹0.00` API spend).

## 1. Design Summary

- **Immutable source**: Urdu lines are tokenised with existing `tokenise_misra()` (`SourceToken`).
- **Target parsing**: `tokenize_target_script()` preserves Roman case, retroflexes, apostrophes, hiatus dots, Devanagari nuqtas, chandrabindu, combining marks, and takhallus single quotes while recording explicit trailing connectors (`IZAFAT`, `ATF`, `COMPOUND`, `SPACE`, `END`).
- **Monotonic DP transitions**:
  - `1:1` (source word ↔ target atom)
  - `atf_fold` (Urdu `left و right` ↔ target `left-o-right`)
  - `1:2` (single Urdu token split into two target atoms, e.g. compounds / `ہائے`)
  - `2:1` (two Urdu tokens merged into one target atom)
  - `skip_src` / `skip_tgt` (explicit unaligned abstention)
- **Transition cost evidence**: Exact read-only lexical hit (`0.0`), lexical skeleton match (`0.25`), rule-rendered skeleton match (`0.35`), normalised Levenshtein distance bins (`near`/`weak`/`low_compat`), and explicit penalties for splits/merges/skips.
- **Explicit abstention statuses**: `structurally_aligned`, `ambiguous_alignment`, `partial_alignment`, `failed_alignment`, `manual_review_required`.

## 2. Corpus Alignment Results (`1,766` lines)

| Alignment Status | Lines | Share |
| --- | ---: | ---: |
| `structurally_aligned` | `1,729` | `97.90%` |
| `manual_review_required` | `28` | `1.59%` |
| `partial_alignment` | `7` | `0.40%` |
| `ambiguous_alignment` | `2` | `0.11%` |
| `failed_alignment` | `0` | `0.00%` |

| Token-Level Metric | Value |
| --- | ---: |
| Source content tokens aligned in **both** scripts | `15,298 / 15,302` (`99.97%`) |
| Ambiguous DP tie steps | `9` |
| Cross-script connector disagreement lines | `8` (`0.45%`) |

### Failure & Abstention Reason Breakdown

Note: one line may carry more than one reason.

| Reason Code | Occurrences |
| --- | ---: |
| `low_compat_pairs` | `21` |
| `cross_script_connector_disagreement` | `8` |
| `ambiguous_dp_ties` | `8` |
| `unaligned_tgt` | `5` |
| `unaligned_src` | `4` |

## 3. Unit-Test Verification

`evaluation/tests/test_corpus_alignment.py` covers `20` strictly synthetic (author-created) cases: valid alignment, missing script, duplicate detection, repeated Urdu tokens, `1:2`/`2:1` segmentation, chained Izāfat, standalone `و` Atf folding, compound hyphens, Persian plural `ہائے`, punctuation, apostrophes, combining marks, non-BMP characters, missing lexicon entries, ambiguous DP ties, cross-script connector disagreements, Roman notation variations (`x`/`ś`), failed-alignment abstention, permission-status preservation + blank `poet_slug` inference, and duplicate-clustered poem splitting.

Result: **`167 passed, 1 deselected`** (full offline pytest suite).

## 4. Assessment

Monotonic DP alignment over this clean three-script corpus is **highly feasible** (`97.90%` structurally aligned, `99.97%` token reach, only `37` non-clean lines needing manual review). However, structural alignment does **not** certify linguistic correctness of the unreviewed reference readings; all non-clean lines are quarantined in `08_alignment_failures.tsv` and `06_cross_script_disagreements.tsv`, and homograph/candidate extraction reads only `structurally_aligned` `1:1` pairs.
