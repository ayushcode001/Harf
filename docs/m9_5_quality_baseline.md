# M9.5 — Human-Reviewed Quality Baseline (`R0`)

> **Dataset classification**: `data/private/m9_page_review/gold_v1.jsonl` is **human-reviewed development data** (explicit owner approval of the editorial proposals in `Harf_M9_Review.xlsx`, SHA-256 `2c315adbfcf4622f690b9ee529e4d92e9b249cc1249c46802b5fa8f1fdaf8a29`). It is **not** a blind held-out benchmark. Original workbook dropdown column H still reads `Pending` (33/33) because approval was communicated subsequently on 2026-12-26; the workbook is preserved unmodified. `scan_04.png` remained strictly reserved and untouched. Zero private poetry text appears in this document.

## 1. Frozen Reference Composition
- **Total rows**: `33` (`scan_01`: 12 poetic lines, `scan_02`: 10 poetic lines + 1 dedication, `scan_03`: 10 poetic lines).
- **Couplets**: `16` (`32` poetic lines used in poetry metrics).
- **Dedications**: `1` (`scan_02_L01`, excluded from poetry metrics, retained in layout evaluation).

## 2. OCR Quality vs Owner-Approved Urdu (Sarvam Document AI Parse `P0`)
| Scope | `CER_strict` | `CER_norm` | `WER_strict` | `WER_norm` | Exact Lines | Reading Order |
|---|---:|---:|---:|---:|---:|---:|
| All 33 rows (incl. dedication) | **0.0026** | **0.0026** | **0.0108** | **0.0108** | **31/33 (93.9%)** | **33/33** |
| Poetic 32 lines | 0.0026 | 0.0026 | — | 0.0109 | 30/32 (93.8%) | 32/32 |

Only 2 OCR lines required correction: 1 word-boundary split shift (`scan_01_L08`) and 1 single-dot consonant confusion (`scan_03_L07`).

## 3. Frozen M9 Baseline Transliteration Metrics (`R0`, 32 Poetic Lines)
| Metric | Devanagari | Roman Urdu |
|---|---:|---:|
| Exact line match | 9/32 (28.12%) | 8/32 (25.00%) |
| Both scripts exact line | 3/32 (9.38%) | — |
| Non-nuqta / loose-phonetic line match | 9/32 (28.12%) | 17/32 (53.12%) |
| Complete sher exact | 2/16 (12.50%) | 0/16 (0.00%) |
| Word exactness | 85.87% | 85.50% |
| Corrections per 100 words | 14.13 | 14.50 |
| Izāfat precision / recall / F1 | 0.4667 / 0.5833 / 0.5185 | 0.5333 / 0.6667 / 0.5926 |
| Atf precision / recall / F1 | 0.8000 / 0.8000 / 0.8000 | 0.8000 / 0.8000 / 0.8000 |
| Chained Izāfat exact | 2/3 | 1/3 |
| Nasal marker counts (pred/gold) | 45/45 | 41/43 |
| Non-canonical Roman token occurrences | — | 13 (12 unique) |
| Degraded chunks | 4/17 (23.5%) | 4/17 (23.5%) |

## 4. Oracle Candidate Recall (227 Aligned Tokens)
- **OOV tokens**: `33` (`14.5%`).
- **Exact Devanagari form present in store**: `170/227` (`74.9%`; `24` in-store tokens lacked exact approved Devanagari form).
- **Exact Roman form present in store**: `191/227` (`84.1%`; `3` in-store tokens lacked exact approved Roman form).
- **Exact BOTH forms present in store**: `167/227` (`73.6%`).
