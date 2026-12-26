# M9 — Aggregate OCR & End-to-End Evaluation Results

> **Privacy & honesty notice**: Only owner-authorised scans (`scan_03.png` primary dev page, plus `scan_01.png` and `scan_02.png`) were processed. `scan_04.png` remained strictly reserved and untouched. No private verse text, raw OCR outputs, or screenshots are committed to Git. Human-verified OCR ground truth has not yet been entered into `data/private/m9_page_review/page_review_sheet.tsv`; CER/WER numbers below measure **Tesseract relative to Sarvam Document AI output**, not final human-gold OCR accuracy.

## 1. Authorised Scan Inventory (Verified Locally)
| Scan | Dimensions | Bytes | SHA-256 (prefix) | Status |
|---|---|---|---|---|
| `scan_03.png` | 292×542 | 171,367 | `4f2527496aa10da4` | Primary dev page (authorised) |
| `scan_01.png` | 342×628 | 223,231 | `da75400817febc2a` | Secondary test (authorised) |
| `scan_02.png` | 297×596 | 173,544 | `b84a4b5b03047106` | Secondary test (authorised) |
| `scan_04.png` | 312×546 | 159,386 | `a7b17be1eee678a3` | **Strictly reserved — untouched** |

## 2. Tesseract `urd.traineddata` Preprocessing Sweep (`scan_03.png`, Offline)
| PSM | Variant | Chars | Words | Lines | Mean Word Conf | Latency |
|---|---|---:|---:|---:|---:|---:|
| 6 | **P0 (orig)** | **267** | **71** | **11** | **50.71%** | 291 ms |
| 6 | P1 (gray+contrast) | 255 | 69 | 11 | 47.43% | 303 ms |
| 6 | P2 (2× upscale) | 193 | 55 | 9 | 48.11% | 390 ms |
| 6 | P3 (3×+unsharp) | 184 | 51 | 8 | 46.41% | 492 ms |
| 6 | P4 (local thresh) | 128 | 37 | 9 | 48.12% | 268 ms |
| 6 | P5 (auto-deskew, 0° detected) | 267 | 71 | 11 | 50.71% | 355 ms |
| 4 | P0 | 188 | 51 | 9 | 48.14% | 250 ms |
| 4 | P2 | 235 | 66 | 11 | 43.46% | 426 ms |
| 4 | P3 | 215 | 63 | 10 | 44.51% | 632 ms |
| 4 | P4 | 213 | 63 | 12 | 48.66% | 364 ms |

**Finding**: Simple upscaling (`P2`/`P3`) and thresholding (`P4`) **degraded** Tesseract `psm=6` on low-res Nastaliq. `P0` was the strongest local Tesseract baseline on `scan_03.png`.

## 3. Sarvam Document AI Parse vs Tesseract `P0` (`psm=6`)
- On `scan_03.png`, Sarvam Document AI **`P0` and `P2` returned 100% byte-identical Urdu text** (`339 chars, 78 words, 10 lines, 5 couplet blocks`). Therefore `P0` was selected for `scan_01` and `scan_02`.

| Scan | Doc AI Chars / Words / Lines / Blocks | Doc AI Latency | Doc AI Cost | Tess `P0` Conf | Tess `P0` vs Doc AI `CER_norm` | Tess `P0` vs Doc AI `WER_norm` |
|---|---:|---:|---:|---:|---:|---:|
| `scan_03.png` | 339 / 78 / 10 / **5** | 2.65 s | ₹0.50 | 50.71% | 0.4012 | 0.8333 |
| `scan_01.png` | 429 / 104 / 12 / 1 | 2.71 s | ₹0.50 | 42.35% | 0.5401 | 0.8462 |
| `scan_02.png` | 393 / 96 / 11 / 1 | 2.57 s | ₹0.50 | 46.69% | 0.4496 | 0.8229 |

**Diacritic retention in Doc AI `P0` output**:
- `scan_03.png`: 9 `noon_ghunna_letter` (`ں`), 0 combining vowel marks/takhallus.
- `scan_01.png`: 22 `noon_ghunna_letter`, 0 combining vowel marks/takhallus.
- `scan_02.png`: 9 `noon_ghunna_letter`, 1 `hamza_above`, 0 combining vowel marks/takhallus.

## 4. End-to-End M8 AI Hybrid Transliteration — Chunk Size Impact
Running the **exact frozen M8 engine** over the Doc AI `P0` extracted text exposed a dramatic operational sensitivity to chunk size:

| Chunking Strategy | Total Chunks | `hybrid_ok` | `hybrid_degraded` | `hybrid_failed` | Unresolved Tokens | Total Cost (ex-GST) |
|---|---:|---:|---:|---:|---:|---:|
| Initial (`max_lines=6`) | 7 | **1 (14.3%)** | 5 | 1 | 2 | ₹0.702841 |
| **Final (`max_lines=2`, couplet)** | **17** | **13 (76.5%)** | **4** | **0 (0%)** | **0** | **₹0.743891** |

- Per-page final breakdown (2-line couplet chunks):
  - `scan_03.png`: 5 chunks (`hybrid_ok`: 3, `hybrid_degraded`: 2, `failed`: 0, `unresolved`: 0, ₹0.216569).
  - `scan_01.png`: 6 chunks (`hybrid_ok`: 5, `hybrid_degraded`: 1, `failed`: 0, `unresolved`: 0, ₹0.267390).
  - `scan_02.png`: 6 chunks (`hybrid_ok`: 5, `hybrid_degraded`: 1, `failed`: 0, `unresolved`: 0, ₹0.259932).

## 5. M9 Live API Expenditure (ex-GST)
| Item | Cost (INR) |
|---|---:|
| First `scan_03` Doc AI `P0` (unretrieved `include="boxes"` bug, completed server-side) | ₹0.500000 |
| `scan_03` Doc AI `P0` + `P2` | ₹1.000000 |
| `scan_01` + `scan_02` Doc AI `P0` | ₹1.000000 |
| M8 AI Hybrid transliteration — 6-line run (3 pages) | ₹0.702841 |
| M8 AI Hybrid transliteration — 2-line couplet run (3 pages) | ₹0.743891 |
| **Total M9 Expenditure** | **₹3.946732** (cap: ₹25.00) |
| **Cumulative Project Expenditure (M0–M9)** | **₹9.552551** (of 1,100 credits) |

## 6. Local Human Review Artifacts (Gitignored)
- `data/private/m9_page_review/page_review_sheet.tsv` (UTF-8-BOM for Excel/LibreOffice).
- `data/private/m9_page_review/comparison_report.html` (side-by-side 3-script report for owner QA).
