# M9.6 — Boundary Reliability, Evaluation Correctness & Pre-Holdout Freeze

> **Scope & integrity**: Narrow reliability milestone prior to reserved-page evaluation. Zero new linguistic architectures, zero lexicon expansion, zero frontend redesign, zero OCR preprocessing changes. **`scan_04.png` was NOT inspected, opened, hashed, OCR'd, or transmitted.** Zero private poetry appears in this document.

## 1. Exact Cause of the M9.5 Izāfat F1 Disagreement (`0.6154` vs `0.7692`)
- **Finding**: **100% evaluation-script bug — NOT a cross-script IR or rendering bug.**
- `evaluate_m9_5.py`'s `_pair_set()` keyed Izāfat/Atf pairs by **rendered target surface strings** rather than Urdu source-token slots. Five unrelated word-spelling mismatches (`scan_01_L07`, `scan_01_L09`, `scan_01_L10`, `scan_02_L03`, `scan_03_L03`) falsely turned true-positive source boundaries into `FP + FN` in one script while passing in the other.
- **Verified reference link counts (`gold_v1.jsonl`, 32 poetic lines)**:
  - Izāfat: **`12` Devanagari, `12` Roman**.
  - Atf: **`5` Devanagari, `5` Roman**.
- **Corrected 3-layer source-aligned evaluation (`evaluate_m9_6.py`)**:
  - Historical `R0` (frozen M9): Izāfat **`TP=12, FP=3, FN=0, P=0.8000, R=1.0000, F1=0.8889`** in **both** scripts (Atf **`5/5, F1=1.0000`**; `0` cross-script mismatches; `0` unscorable lines).
  - Historical `B0` (M9.5 `R3.1`): Izāfat **`TP=12, FP=2, FN=0, P=0.8571, R=1.0000, F1=0.9231`** in **both** scripts (Atf **`4/5, F1=0.8889`**; `0` cross-script mismatches; `0` unscorable lines).

## 2. Controlled `B0` vs `B1` Reliability Comparison
- **`B0`**: Source-addressed `r` dict + positional `b` array (`R3.1`).
- **`B1`**: Source-addressed `r` dict + **source-addressed `b` dict** (`{"b0": "S", "b3": "I", ...}`, `compact_selector.py`, backwards compatible with positional lists; never guesses positions when keys are invalid/missing).

| Metric (32 human-reviewed dev lines / 16 couplets) | `R0` (Frozen M9) | `B0` (Addressed `r`) | **`B1` (Addressed `r` + `b`)** |
|---|---:|---:|---:|
| **`hybrid_ok` couplets** | 13/17 (76.5%) | 14/16 (87.5%) | **15/16 (93.8%)** |
| `hybrid_degraded` / `hybrid_failed` | 4 / 0 | 2 / 0 | **1 / 0** |
| `invalid_r` / `invalid_b` warnings | 3 / 1 | 0 / 2 | **0 / 0 (eliminated)** |
| Repeatability (3 hard couplets, Pass 1 == Pass 2) | — | — | **3/3 (100% exact D & R)** |
| **Layer A** Izāfat TP / FP / FN (both scripts) | 12 / 3 / 0 | 12 / 2 / 0 | **12 / 1 / 0** |
| **Layer A** Izāfat P / R / F1 (both scripts) | 0.8000 / 1.0000 / 0.8889 | 0.8571 / 1.0000 / 0.9231 | **0.9231 / 1.0000 / 0.9600** |
| **Layer A** Atf P / R / F1 (both scripts) | 1.0 / 1.0 / 1.0 | 1.0 / 0.8 / 0.8889 | **1.0 / 1.0 / 1.0000** |
| **Layer B** Cross-script rendering fidelity | 32/32 | 32/32 | **32/32 (100%)** |
| **Layer C** Devanagari exact lines | 9/32 (28.1%) | 24/32 (75.0%) | **26/32 (81.3%)** |
| **Layer C** Roman exact lines | 8/32 (25.0%) | 20/32 (62.5%) | **22/32 (68.8%)** |
| **Layer C** BOTH exact lines | 3/32 (9.4%) | 17/32 (53.1%) | **19/32 (59.4%)** |
| **Layer C** Complete sher exact (Deva / Rom / Both) | 2 / 0 / 0 | 10 / 6 / 5 | **11 / 7 / 6** *(of 16)* |
| Positional token exactness (Deva / Rom) | 85.9% / 85.5% | 96.3% / 94.8% | **97.8% / 96.3%** |
| Word edit distance (Deva / Rom) | 38 / 39 | 8 / 12 | **6 / 10** |
| Corrections / 100 ref words (Deva / Rom) | 14.13 / 14.50 | 2.97 / 4.46 | **2.23 / 3.72** |
| Char edit distance / CER (Deva) | 55 (0.0469) | 15 (0.0128) | **9 (0.0077)** |
| Char edit distance / CER (Rom) | 75 (0.0564) | 23 (0.0173) | **17 (0.0128)** |

## 3. Metric Consistency Note
Earlier M9.5 tables juxtaposed `positional_token_exactness` (`zip()` by index) with `corrections_per_100_ref_words` (Levenshtein word edit distance). When an Atf connector splits into 3 tokens (`scan_01_L03`), `zip()` shifts every subsequent token in that line, making `100% − positional_exactness` exceed the true edit distance rate. Both metrics are now reported with raw denominators in Layer C.

## 4. Regression & Cache Audit
- `scan_01_L03`: **Fixed** (`(True, True, 'hybrid_ok')` — Atf `5/5` restored).
- `scan_03_L05`: **Fixed** (`(True, True, 'hybrid_ok')` — no extra Izāfat before temporal adverbial).
- `scan_01_L02`: `(True, False, 'hybrid_ok')` — Devanagari exact; harmless editorial apostrophe only in Roman.
- Remaining single Izāfat FP: `scan_01_L04` (`slot_idx: 2`, `gold=S`, `pred=I`).
- Remaining degraded couplet: `scan_02_C03` (`fallback_tokens:1`, `0` malformed `r`/`b` warnings).
- **`l3_fallback_cache` isolation verified**: stored in a separate SQLite table never queried by `LexicalStore.lookup()`, so cached L3 outputs cannot overwrite or mask L1/L2 homographs.

## 5. Human Review Template & Reserved-Page Freeze
- Optional blank 4-grade (`A`/`B`/`C`/`D`) human recitation review template (never auto-graded): `data/private/m9_page_review/recitation_review_template.tsv` (gitignored).
- Frozen reserved-page protocol & immutable runner: [reserved_page_protocol.md](reserved_page_protocol.md) and [run_reserved_page_eval.py](../scripts/run_reserved_page_eval.py).

## 6. M9.6 Live API Expenditure (ex-GST)
- `B1` 16-couplet run + 3-couplet repeatability pass 2: **`₹0.879398`** (`17.6%` of ₹5.00 cap).
- Cumulative M0–M9.6: **`₹11.837861`** (of 1,100 credits; Indus billing not yet reconciled).
