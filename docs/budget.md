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
| **Total** | **1,100** | **0.015407** (est. ex-GST) | **M0 live ceiling: ₹2.00** |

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

*Cumulative M0 estimated spend: **₹0.015407** ex-GST (actual dashboard billing not yet reconciled). M1 spend: **₹0.00** (zero live API calls). Forecast for hybrid selective routing: ~₹0.01801/sher ex-GST (50 shers ≈ ₹0.90, 500 shers ≈ ₹9.01, 1,000 shers ≈ ₹18.01) — see [docs/research/06_sarvam_inference_strategy.md](research/06_sarvam_inference_strategy.md).*

## Accounting Schema Design

Implemented in `backend/app/schemas/common.py` (`UsageRecord`); local SQLite persistence planned for M4/M5 at `local_cache/harf_usage.sqlite3` (gitignored). Private input text is excluded by default.
