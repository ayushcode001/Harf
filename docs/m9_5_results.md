# M9.5 — Controlled Before-and-After Results (`R0` → `R3.1`)

> **Important**: All numbers below are measured on **human-reviewed development data** (`data/private/m9_page_review/gold_v1.jsonl`, 32 poetic lines / 16 couplets + 1 dedication across `scan_01`, `scan_02`, `scan_03`). They are **not** a blind benchmark. `scan_04.png` remained strictly reserved and untouched. Zero private poetry text appears in this document.

## 1. Controlled Comparison Table
| Metric | `R0` (Frozen M9) | `R1` (Roman Canon Only) | `R2` (Offline) | `R3` (Live + Fixed) | **`R3.1` (Source-Addressed `r`)** |
|---|---:|---:|---:|---:|---:|
| Devanagari exact lines | 9/32 (28.1%) | 9/32 (28.1%) | 11/32 (34.4%) | **24/32 (75.0%)** | **24/32 (75.0%)** |
| Roman exact lines | 8/32 (25.0%) | 12/32 (37.5%) | 6/32 (18.8%) | 19/32 (59.4%) | **20/32 (62.5%)** |
| Both scripts exact lines | 3/32 (9.4%) | 5/32 (15.6%) | 5/32 (15.6%) | **17/32 (53.1%)** | **17/32 (53.1%)** |
| Roman loose phonetic lines | 17/32 (53.1%) | 18/32 (56.3%) | 6/32 (18.8%) | **26/32 (81.3%)** | **26/32 (81.3%)** |
| Complete sher exact (Deva / Rom / Both) | 2 / 0 / 0 | 2 / 1 / 1 | 1 / 0 / 0 | 9 / 5 / 4 | **10 / 6 / 5** *(of 16)* |
| Word exactness (Deva / Rom) | 85.9% / 85.5% | 85.9% / 90.3% | 83.3% / 78.8% | **97.0% / 95.5%** | 96.3% / 94.8% |
| Corrections / 100 words (Deva / Rom) | 14.13 / 14.50 | 14.13 / 9.67 | 11.15 / 15.61 | **2.97 / 4.46** | **2.97 / 4.46** |
| Izāfat F1 (Deva / Rom) | 0.5185 / 0.5926 | 0.5185 / 0.7407 | 0.2858 / 0.1428 | **0.6154 / 0.7692** | **0.6154 / 0.7692** |
| Atf F1 (Deva / Rom) | 0.8000 / 0.8000 | 0.8000 / 0.8000 | 0.0 / 0.0 | **1.0000 / 1.0000** | 0.6667 / 0.6667 *(2 `invalid_b_length`)* |
| Nasal markers (Deva / Rom) | 45/45 / 41/43 | 45/45 / 41/43 | 44/45 / 43/43 | **45/45 / 42/43** | **45/45 / 42/43** |
| Non-canonical Roman tokens | 13 | **0** | **0** | **0** *(regex fixed)* | **0** |
| Degraded chunks | 4/17 (23.5%) | 4/17 | 0/16 | 4/16 (25.0%) | **2/16 (12.5%)** |
| `invalid_r_length` failures | 1/17 | — | 0 | 4/16 | **0/16 (100% eliminated)** |
| `out_of_range_r_index` failures | 2/17 | — | 0 | 0/16 | **0/16 (100% eliminated)** |
| Live cost (INR, ex-GST) | ₹0.743891 | ₹0.00 | ₹0.00 | ₹0.726070 | **₹0.679842** |

## 2. Non-Destructive OCR & Ghazal Consistency Audit (Offline, ₹0.00)
| Scan | Poetic Lines | Excluded Roles | Couplet Groups | Boundary Suggestions | Dot Flags | Radif Detected |
|---|---:|---|---:|---:|---:|---|
| `scan_01` | 12 | `[]` | 0 | **1** *(line 7, `shift=2`, exact OCR error!)* | 19 | Yes (`7/12`, 0 inconsistent) |
| `scan_02` | 10 | **`["dedication"]`** | 0 | 0 | 17 | Yes (`6/10`, 0 inconsistent) |
| `scan_03` | 10 | `[]` | **5** | 0 | 9 | Yes (`6/10`, 0 inconsistent) |

## 3. Private Local Review Report (Gitignored)
- `data/private/m9_page_review/gold_v1.jsonl`
- `data/private/m9_page_review/m9_5_before_after_report.html` (all 32 poetic lines: `R0` / `R3.1` / `gold_v1`)

## 4. M9.5 Live API Expenditure (ex-GST)
- `R3_live_approved_urdu`: `₹0.726070`
- `R3_1_addressed_r`: `₹0.679842`
- **Total M9.5**: **`₹1.405912`** (7.0% of ₹20.00 cap)
- **Cumulative M0–M9.5**: **`₹10.958463`** (of 1,100 credits; Indus billing not yet reconciled)

## 5. Readiness for Reserved-Page Evaluation (`scan_04.png`)
Harf is **ready** for a single, clean, blind evaluation on reserved `scan_04.png` once explicitly authorised by the project owner. Applying the same source-addressed dictionary pattern to `b` (`invalid_b_length` caused the final 2 degraded couplets and the `Atf` dip) is the highest-leverage next engineering polish.
