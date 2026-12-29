# API Budget & Usage Accounting

**Total available credits**: 1,100 credits (note: hackathon website states 1,000 starter credits).
All category caps below are **ceilings**, not spending targets.

| Category | Ceiling (INR / credits) | Spent (INR) | Notes |
| --- | ---: | ---: | --- |
| Model comparison & reasoning | 300 | 0.00 | B1/B2/B3 comparisons |
| Vowel & Izāfat experiments | 200 | 0.00 | Targeted linguistic ablations |
| Benchmarking & error analysis | 200 | 0.00 | Held-out & regression evals |
| Prosody experiments | 100 | 0.00 | Optional P2 |
| Optional OCR feasibility testing | 50 | 0.00 | Optional P2 |
| Final demonstration | 50 | 0.00 | Demo & smoke verification |
| Contingency | 200 | 0.00 | Reserve |
| **Total** | **1,100** | **13.279878** (est. ex-GST) | **M9.5 ₹1.4059; M9.6 ₹0.8794; MF A0/A3/A5 ₹1.4420** |

## Verified Pricing Reference (`docs.sarvam.ai`, checked 2026-12-25, ex-GST)

| Model | Input / 1M tokens | Cached Input / 1M | Output / 1M tokens |
| --- | ---: | ---: | ---: |
| `sarvam-105b` | ₹10.00 | ₹0.25 | ₹25.00 |
| `sarvam-105b-conversations` | ₹10.00 | ₹0.25 | ₹25.00 |
| `sarvam-prism` | ₹4.00 | — | ₹0.00 |
| `glm5.3` | ₹126.00 | ₹20.00 | ₹390.00 |
| `deepseekv4.1-flash-1017` / `1214` | ₹14.00 | — | ₹55.00 |
| `qwen38-27b` | ₹18.00 | — | ₹230.00 |

*Note: Verify exact live pricing on `docs.sarvam.ai/api/getting-started/pricing` before large experiments.*

## Usage Log

| Timestamp (IST) | Experiment ID | Provider | Model ID | Input Tokens | Output Tokens | Est. Cost (INR, ex-GST) | Actual Cost (INR) | Status |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| 2026-12-25 | `m0_smoke_test` (default reasoning, `max_tokens=160`) | sarvam | `sarvam-105b` | 83 | 160 | 0.004830 | Unverified | OK (thinking truncated) |
| 2026-12-25 | `m0_smoke_test` (`reasoning_effort=low`, `max_tokens=350`) | sarvam | `sarvam-105b` | 83 | 350 | 0.008956 | Unverified | OK (349/350 reasoning tokens; truncated) |
| 2026-12-25 | `m0_smoke_test` (`reasoning_effort=none`, `max_tokens=200`) | sarvam | `sarvam-105b` | 87 | 55 | 0.001621 | Unverified | OK (`finish_reason=stop`, 563.72 ms) |
| 2026-12-25 | `m4_baselines_and_pilots` (64 live calls: 57×`105b`, 4×`prism`, 3×`deepseekv4.1-flash-1017`) | sarvam | mixed | 24,011 | 23,615 | 0.712871 | Unverified | 34 OK / 30 `invalid_json` (E3 truncation) |
| 2026-12-25 | `m5_hybrid_h0_h4_and_prism_order` (92 live calls: 17×`105b`, 51×`deepseek`+`prism`, 24×`prism` fwd/rev) | sarvam | mixed | 28,726 | 1,682 | 0.404352 | Unverified | 100% H2–H4 valid compact; 12/12 Prism order-invariant |
| 2026-12-25 | `m6_r0_r7_and_32case_suites` (dev_sher R1–R5, 16 probes R4, 32-case contrastive × 2 models × 2 rot, 32-case Prism fwd/rev) | sarvam | mixed | — | — | 0.669678 | Unverified | `R5_ds` exact `dev_sher` match; `DS` contrastive `29/32` |
| 2026-12-25 | `m7_api_live_check` (1 `dev_sher` production `POST /api/transliterate` check, `contrastive_enabled=true`) | sarvam | `deepseekv4.1-flash-1017` | 3,703 | 108 | 0.057782 | Unverified | 200 OK, exact match, 0 warnings, 4,311.81 ms |
| 2026-12-26 | `m7_5_hybrid_diagnostics` (`dev_sher` direct+proxy+live verify, `REG01` & `REG02` ± contrastive; 7 live runs) | sarvam | `deepseekv4.1-flash-1017` | — | — | 0.378405 | Unverified | All `200 OK`; `dev_sher` `hybrid_ok`; `REG01`/`REG02` analysed |
| 2026-12-26 | `m8_izafat_ablations_and_verify` (110-case `I0`–`I7`, 32-case `105b`, `ROT1-16`, probes, live `dev_sher`/`REG01`/`REG02`) | sarvam | mixed | — | — | 3.367324 | Unverified | `I4` prod `90/110`, `F1=0.882`, `PP=8/8`, `exp=7/7` |
| 2026-12-26 | `m9_doc_ai_and_page_eval` (5× Doc AI Parse pages incl. ₹0.50 `include="boxes"` bug test + 6-line & 2-line M8 hybrid runs on `scan_03`/`01`/`02`) | sarvam | `doc-ai-parse-v1` + `deepseekv4.1-flash-1017` | — | — | 3.946732 | Unverified | 2-line chunks: `13/17` `hybrid_ok`, `0` failed, `0` unresolved |
| 2026-12-26 | `m9_5_r3_and_r3_1_addressed_r` (2× 16-couplet live evals on source Urdu only; zero gold sent) | sarvam | `deepseekv4.1-flash-1017` | — | — | 1.405912 | Unverified | Deva exact `24/32 (75%)`, Rom `20/32 (62.5%)`, degraded `2/16` |
| 2026-12-26 | `m9_6_b1_reliability_and_repeat` (16-couplet `B1` + 3-couplet repeat pass 2; zero gold sent) | sarvam | `deepseekv4.1-flash-1017` | — | — | 0.879398 | Unverified | `15/16` `hybrid_ok`, `0/0` invalid `r`/`b`, Izāfat `F1=0.9600`, `3/3` repeat |
| 2026-12-27 | `m9_6_d1_d2_d3_offline_audits` (corpus audit, memory integration, lexicon integrity, experiments) | none (offline) | none | 0 | 0 | 0.000000 | 0.000000 | Offline only (`₹0.00` spend) |
| 2026-12-27 | `m9_6_2_production_repairs_and_p0_p5` (lexical/renderer/morph/cache repairs, replacement DB, P0–P5 eval) | none (offline) | none | 0 | 0 | 0.000000 | 0.000000 | Offline only (`₹0.00` spend) |
| 2026-12-29 | `model_first_decisive_a0_a3_a5` (14 synthetic cases; initial `A0` ₹0.447056 + saved `A0`/`A3`/`A5` ₹0.994961; zero private data) | sarvam | `deepseekv4.1-flash-1017` | — | — | 1.442017 | Unverified | **`A3` 7/14 both, 115/120 D, 8/8 hom, ₹0.1502 (-61.9% vs `A0`)** |

*Cumulative M0–Model-First estimated spend: **₹13.279878** ex-GST (M0–M9.6: ₹11.837861; Model-First A0/A3/A5: ₹1.442017; actual Indus billing not yet reconciled).*

## Accounting Schema Design

Implemented in `backend/app/schemas/common.py` (`UsageRecord`); local SQLite persistence planned for M4/M5 at `local_cache/harf_usage.sqlite3` (gitignored). Private input text is excluded by default.
