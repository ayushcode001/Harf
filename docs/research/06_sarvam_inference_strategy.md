# 06 — Sarvam Inference Strategy & Selective Routing

*Zero live API calls executed during M1 (`₹0` spend). Pricing reflects `docs.sarvam.ai` verified on 2026-12-25 (ex-GST). Platform documentation does not guarantee every model is enabled on our Indus account — verify `GET /v2/models` during M4.*

## 1. Verified Sarvam Product Inventory

| Product | Endpoint / SDK | Verified Capabilities | Verified Pricing (per 1M tokens) | Status for Harf |
| --- | --- | --- | --- | --- |
| **Sarvam 105B** (`sarvam-105b`) | `POST /v2/chat/completions` (`client.chat.completions_v2`) | MoE, 128K context, Urdu supported, `response_format` (`json_schema` / `json_object`), `logprobs`, `reasoning_effort` | ₹10.00 in / ₹0.25 cached / ₹25.00 out | **Verified live in M0** (563.72 ms with `reasoning_effort="none"`) |
| **Sarvam Prism** (`sarvam-prism`) | `POST /v2/systemone` (`client.decisions.create`) | Typed probability decisions (`noul`, `choice`, `score`); zero text generation | ₹4.00 in / ₹0.00 out | **Docs verified; Urdu accuracy unverified** (test in M4) |
| **Token Factory** | `POST /v2/chat/completions`, `GET /v2/models` | Open-weight models hosted in India, OpenAI-compatible | Varies by model (see shortlist) | **Docs verified; account access pending M4** |
| **Sarvam Document AI** | Document AI API | Parsing/extraction; docs list `ur-IN` support | Separate doc pricing | **P2 future Nastaliq OCR feasibility only** |
| **Standalone `/transliterate`** | `/transliterate` | Indic transliteration | — | **Excluded** (`ur-IN` not supported per docs) |

## 2. Role of Each Approved Product

### A. Sarvam 105B — Primary Contextual Reasoning
- Contextual disambiguation of short vowels, homographs, classical poetic forms, and implicit Izāfat over **constrained lexical candidates** returned via `response_format: json_schema`.
- **M0 lesson**: Default and `low` `reasoning_effort` spent up to 349/350 output tokens on `reasoning_content` and truncated. Default to `reasoning_effort="none"` for fast, structured candidate selection; test `low` only on hard ambiguous spans in M4 ablations (`E3`/`E4`).

### B. Sarvam Prism — Conditional Boundary Classifier (Pending M4 Verification)
- Natural fit for `choice` / `noul` boundary checks, e.g., `جنبش لب`:
  - `SPACE`: ordinary separation (`जुम्बिश लब`)
  - `IZAFAT`: Izāfat connector (`जुम्बिश-ए-लब`)
  - `ATF`: Waw-e-Atf (`जुम्बिश-ओ-लब`)
  - `COMPOUND`: compound hyphen
- **Critical caveat**: Docs list English, 10 Indian languages, and Hinglish. **Do not assume Prism understands Perso-Arabic Urdu or that its probabilities are calibrated for classical poetry.** Validate on the dev set in M4 (`E6`) before enabling in routing.

### C. Token Factory — Shortlist of 2 Secondary Candidates
1. **`deepseekv4.1-flash-1017`** *(or `1214`)* — 1M context, **₹14.00 in / ₹55.00 out** (ex-GST). Strongest budget-to-capability candidate for independent verification and disagreement checks.
2. **`glm5.3-flash`** — 1M context, lowest-cost open-weight alternative documented on Token Factory (verify exact live tariff on Indus before benchmarking).
- *Rejected as default*: `glm5.3` (₹126/₹390) and `qwen38-27b` (₹18/₹230 output) are substantially costlier for output-heavy JSON tasks; keep only for targeted diagnostic checks if needed.

## 3. Selective Inference Routing Analysis

| Strategy | Description | Pros | Cons | Recommendation |
| --- | --- | --- | --- | :---: |
| A. `sarvam-105b` only | Raw/direct single call | Simplest | M0 showed script mixing & `janbish` error | Baseline `B1` / `E2` only |
| B. Dict first, 105B if ambiguous | Skip LLM when all tokens unambiguous | Ultra-cheap | Vulnerable to context-dependent homographs (`بر`, `در`, `پر`) | Good partial optimisation |
| C. 105B + conditional Prism | Escalate uncertain boundaries to Prism | Very low extra cost (`₹0.0007`/call) | Depends on unverified Prism Urdu accuracy | Experimental (`E6`) |
| D. 105B + conditional Token Factory | Cross-check flagged spans with 2nd model | Catches systematic 105B mistakes | Higher cost & latency; risk of correlated errors | Experimental (`E7`) |
| **E. Hybrid engine + conditional escalation (Recommended)** | Lexicon candidates → `sarvam-105b` JSON schema → deterministic validator → conditional Prism / Token Factory only on trigger | Combines linguistic safety, low cost, auditability, and zero blind trust | Slightly more orchestration code | **Default target (`M5`)** |

### Objective Fallback / Escalation Triggers
1. Schema validation failure, truncated response (`finish_reason == "length"`), or token-count mismatch.
2. Unexpected script mixing (e.g., Perso-Arabic characters leaked into Devanagari/Roman).
3. Contradiction with explicit source diacritics (`U+0650`, `U+0654`, `U+06BA`).
4. Unknown (OOV) word with no lexicon entry and non-trivial consonant cluster.
5. Multiple valid lexical readings or conflicting grammatical boundary clues.
6. Low candidate separation (when `logprobs` or Prism probabilities are available) or model disagreement.
7. Optional P2: metrical inconsistency against a user-supplied *bahr*.

> **Anti-circularity rule**: Never treat agreement between two LLMs as ground-truth proof. When escalating, swap candidate order or use distinct prompts to reduce positional bias.

## 4. Symbolic & Forecast Cost Estimates (Ex-GST, Clearly Labelled Assumptions)

**Assumptions** (not measured benchmarks!):
- Primary `sarvam-105b` call (`reasoning_effort="none"`): ~600 input tokens, ~220 output tokens → **₹0.0115 / sher**.
- Conditional `deepseekv4.1-flash-1017` fallback on **30%** of shers (600 in / 220 out → ₹0.0205 × 0.30) → **₹0.00615 / sher**.
- Conditional `sarvam-prism` check on **50%** of shers (180 in / 0 out → ₹0.00072 × 0.50) → **₹0.00036 / sher**.
- Combined selective-routing forecast: **~₹0.01801 / sher** *(vs ~₹0.033 / sher if adding ~600 reasoning tokens on `sarvam-105b`)*.

| Scale (Couplets) | `sarvam-105b` Only (`none`) | Hybrid Selective Routing | Hybrid + `low` Reasoning (~600 tok) |
| ---: | ---: | ---: | ---: |
| **50 shers** | ₹0.58 | **₹0.90** | ₹1.65 |
| **100 shers** | ₹1.15 | **₹1.80** | ₹3.30 |
| **500 shers** | ₹5.75 | **₹9.01** | ₹16.51 |
| **1,000 shers** | ₹11.50 | **₹18.01** | ₹33.01 |

**Budget takeaway**: Our 1,100-credit ceiling provides >30× headroom over a 1,000-sher evaluation run. Cost discipline should focus on preventing runaway retries/loops and excessive reasoning tokens, not starving quality experiments.
