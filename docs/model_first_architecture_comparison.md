# Model-First Linguistic Reconstruction — Architecture Audit & Comparison (`A0`–`A7`)

**Status**: Experimental pathway implemented offline and isolated behind a disabled-by-default flag (`experimental_model_first=False` / CLI `--dry-run`). **Not activated in production.**  
**Lexical freeze**: Zero dictionary additions, zero new datasets, zero corpus overrides, zero hardcoded word rules.  
**API spend in this phase**: **₹0.00** (zero live calls; zero access to `scan_04.png`, `data/private/`, or owner workbooks).

---

## 1. Code-Verified Failure Chain Audit of Frozen Production Engine (`A0`)

Traced directly through `poetry_orchestrator.py`, `hybrid_pipeline.py`, `compact_selector.py`, `phrase_selector.py`, and `unknown_resolver.py`:

| Stage | Observed Behavior in `A0` | Classification |
| --- | --- | --- |
| **Chunking** (`poetry_orchestrator.py`) | Default `chunk_max_lines=2` sends 1 couplet at a time. **No wider ghazal context** (radif, qafiya, repeating refrains, speaker/gender cues) reaches any model call. | Pre-inference context loss |
| **Tokenisation** (`unicode_utils.py`) | Whitespace strictly locks word boundaries before inference. Merged OCR words (`شامِغم`) or split suffixes (`آ س مان`, `ہو گی`) cannot be re-segmented (`1:many` / `many:1` unsupported). | Pre-inference structural constraint |
| **Candidate generation** (`compact_selector.py:130`) | `if len(labels) <= 1: continue` **locks single-candidate L1/L2 entries offline**. The model can never propose a classical poetic alternate or repair an incomplete/wrong dictionary entry. | Harmful architectural constraint |
| **L3 unknown resolution** (`hybrid_pipeline.py:567`) | Runs **only** on 0-candidate OOV tokens (`unknown_tokens`). Any word with even one wrong/incomplete dictionary reading is silently skipped. | Harmful architectural constraint |
| **Joint phrase selector** (`hybrid_pipeline.py:706–715`) | Receives **`urdu_context=raw_line` (1 single misra — not even the partner line of the sher!)**, hard-codes `use_paraphrase_instruction=False`, drops `COMPOUND` on multi-boundary windows (`len(window) > 1`), and consumes **pre-selected Roman tokens** already biased by compact selector picks. | Context loss + error propagation |
| **Contrastive document budget** (`poetry_orchestrator.py`) | `max_document_contrastive_calls=24` exhausts after ~4–8 couplets on full ghazals, disabling joint boundary disambiguation for later couplets. | Budget / orchestration cap |
| **Post-inference precedence** (`compact_selector.py:422–455`) | `explicit_mark > Persian rule > known_compounds > MWE > grammar_guard > model`. Valid MWE/postposition guards help against FP, but can also override legitimate model boundary choices; malformed compact JSON falls back to `cand[0]`. | Post-inference overwrite |
| **Few-shot retrieval** | **NOT active in production.** Zero calls to `grammatical_retrieval.py` exist in `hybrid_pipeline.py`, `compact_selector.py`, `phrase_selector.py`, or `unknown_resolver.py`. Production is **100% zero-shot**. | Audit finding |
| **Caching** (`unknown_resolver.py`) | Legacy `l3_fallback_cache` is surface-only (`PK lookup_key`). M9.6.3 fixed `l3_decision_cache` to key on `line_id` + SHA-256 fingerprint and honour `use_cache=False` (zero reads/writes). | Fixed in M9.6.3 (still no wider ghazal key) |

**Which errors are NOT the model's fault?**
- **Before inference**: missing wider ghazal context, single-misra phrase selector input, locked whitespace segmentation, 0-candidate-only L3 trigger, closed single-candidate dictionary lock.
- **After inference**: `cand[0]` silent default on partial compact output, multi-window `COMPOUND` exclusion, renderer/editorial mismatches (`ī`/`ii`, `T`/`ṭ`, optional apostrophes), and contrastive budget exhaustion mid-ghazal.

---

## 2. Experimental Model-First Architectures (`A0`–`A7`)

Implemented in `backend/app/engine/model_first_engine.py`, `model_first_prompts.py`, `model_first_validators.py`, and `backend/app/schemas/model_first.py` (strictly isolated; zero changes to active routes):

| ID | Architecture | Primary Difference vs `A0` |
| --- | --- | --- |
| `A0` | Frozen production hybrid pipeline | Read-only baseline delegation (`orchestrate_poetry_document`) |
| `A1` | Direct zero-shot dual-script | Minimal prompt, no dictionary candidates, emits `{"lines":[{"d","r"}]}` |
| `A2` | Expert linguistic system prompt (0-shot) | Literary editor & Persian grammar specialist prompt; internal prose-order analysis; poetic order preserved; no examples |
| `A3` | Full ghazal context, sher-level generation | Same expert prompt + full `ghazal_context` array alongside `target_lines` |
| `A4` | Model vocalisation + grammar → deterministic renderers | Model emits vocalised Urdu + `S/C/I/A/U/E` codes (no Deva/Roman text); existing `render_vocalised_token` renders deterministically |
| `A5` | Source-aligned Deva & Roman (open vocabulary) | Compact spans (`i`, `s`, optional `c` OCR corr, `v`, `d`, `r`, `b`, `m`, `e`, `u`); supports `1:1`, `1:many`, `many:1`; **no closed dictionary lock** |
| `A6` | `A5` + independent targeted verification/repair pass | Second pass audits spans + validator flags, returns compact `edits[]` only; never blindly re-generates whole poem |
| `A7` | Best base (`A5`/`A6`) + 3 permission-cleared contrastive examples | Adds 3 independently authored patterns (zero fixture/regression overlap) |

### Deterministic Validators & Honest Failure Handling
`model_first_validators.py` validates every span deterministically **without** touching any dictionary:
- Source completeness, ordering, illegal duplication, unexplained deletion/insertion (supporting `1:many` repeated source slices and `many:1` multi-word slices).
- Script contamination (Urdu/Latin in Devanagari; Urdu/Devanagari in Roman).
- Cross-script connector parity (`-ए-` vs `-e-`, `-ओ-` vs `-o-`), duplicate Izāfat (`-ए-ए-`/`-e-e-`), Atf without standalone written `و`.
- Leading orphan hyphens (`-गी`, `-गा`, `-gā`), Izāfat on inflectional particles, dropped explicit Izāfat marks, and model-flagged `unresolved` spans.
- Bounded repair (`max_repairs=1`); failed verification preserves primary output with a warning and marks `status="partial"` — **never** silently substitutes a naive reading as `complete`.

---

## 3. Dry-Run Proposed Live Evaluation Cost Estimate (INR, ex-GST)

Computed directly via `scripts/run_model_first_experiments.py --dry-run` on the **14-case synthetic regression suite** (`evaluation/experiments/model_first_regression_suite.json`, `repeat_runs=1`) using verified pricing in `backend/app/providers/sarvam.py`:

| Model | `A0` | `A1` | `A2` | `A3` | `A4` | `A5` | `A6` | `A7` | Subtotal |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `deepseekv4.1-flash-1017` (₹14/₹55 per 1M) | ₹0.6412 | ₹0.1392 | ₹0.1861 | ₹0.2173 | ₹0.3021 | ₹0.4449 | ₹0.7361 | ₹0.4997 | **₹3.1665** |
| `sarvam-105b` (₹10/₹25 per 1M) | ₹0.4340 | ₹0.0714 | ₹0.1029 | ₹0.1232 | ₹0.1638 | ₹0.2338 | ₹0.4018 | ₹0.2709 | **₹1.8018** |
| **Combined (14 cases × 8 archs × 2 models)** | | | | | | | | | **₹4.9683** |

*Note: `A1`–`A5` are projected **cheaper** than `A0` (because `A0` fires 1 compact call + up to 6 phrase calls per 2-line chunk, inflating input tokens to ~2,800/case).*

### Recommended Smallest Decisive Experiment (`~₹1.27` ex-GST, `< 0.12%` of 1,100 credits)
Before running all 8 architectures × 2 models, run **only** on `deepseekv4.1-flash-1017` over the 14 public-safe synthetic cases (repeat=1):
1. **`A0`** (frozen hybrid baseline) — `~₹0.64`
2. **`A3`** (expert prompt + full ghazal context, 0-shot) — `~₹0.22`
3. **`A5`** (source-aligned open-vocab Deva/Roman + deterministic validator) — `~₹0.44`

**Total decisive check**: **`~₹1.30` ex-GST** (add `A4` `~₹0.30` or `A6` `~₹0.74` **only** if `A5` shows cross-script/Izāfat errors that deterministic rendering or targeted copy-editing can cleanly test).

---

## 4. Integration & Rollback Plan (After Owner Authorises Live Evidence)

1. **Gate**: Promote a model-first variant **only** if it beats `A0` on **end-to-end output exactness** (not retrieval coverage) across homographs, morphology, Izāfat F1, Atf, and cross-script agreement — on both synthetic regressions and an owner-approved held-out set — without rising truncation or omission errors.
2. **Staged activation**: Wire behind `Settings.experimental_model_first: bool = False` in `poetry_orchestrator.py` alongside existing `A0` and `Offline` modes; never remove `A0` or deterministic validators.
3. **Instant rollback**: Setting `EXPERIMENTAL_MODEL_FIRST=false` restores frozen `A0` instantaneously with zero DB migrations or frontend breakage.
