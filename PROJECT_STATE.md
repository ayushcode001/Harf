# PROJECT_STATE.md

*Compact session recovery tracker. Update at the end of every milestone.*

## Demo packaging · 2026-12-30

The Folio interface, image paste support and README screenshots accompany the M10 engine. The single-service wrapper serves `frontend/dist` and defaults to A3 with paid features disabled. The existing Railway demo uses a prebuilt snapshot. Verify the new Railpack source build and review service variables before changing the live deployment. See [deployment notes](README.md#deployment).

## M10 engine checkpoint

- **Milestone**: M10 — Model-First `A3` Production Integration & Low-Latency Reading Experience (**complete offline; `₹0.00` spend; `legacy_hybrid` kept as committed default rollback**)
- **Last updated**: 2026-12-29 (IST)
- **Options recorded at M10**: Flip `HYBRID_STRATEGY=model_first_a3` in local `.env` (restart `uvicorn`) for live `B5` check/demo recording (`~₹0.35–₹0.60`), or submit immediately with instant rollback preserved

## Completed (M10 — `A3` Production Integration, Cache & Progressive SSE, `₹0.00` spend)
- **Honest `A3` gap audit** (`docs/m10_a3_production_report.md`): `1` synthetic ref typo (`जब़ीं`→`जबीं`), `2` minor Roman diacritic omissions (`ṭhanḍī`, `rang`), `1` vowel-length note (`vāda` vs `va.da`), `3` editorial/classical variants (`sub.h`, `saf.ha`, `mutma.in`/`ga.e`/`ā.eñge`/`वो`). Zero omissions/insertions/grammar errors.
- **Backend**:
  - `backend/app/engine/a3_cache.py`: thread-safe LRU+TTL+singleflight cache keyed on full SHA-256 context + line boundaries + model + prompt + convention + params + pipeline version (never caches partial/malformed/error; `bypass_cache=True` zero reads/writes).
  - `backend/app/engine/a3_production.py`: preserved `A3` baseline prompt (`B0`) + refined `A3_PROD_SYSTEM_PROMPT_V2`, monotonic stage timings, batch strategies `B0`–`B5` (default `B5`, `batch_shers=2`, `semaphore=2`, non-blocking `asyncio.to_thread`), strict deterministic validation (zero naive word-count equality), selective single-attempt repair, truthful `annotations_available=False`, and in-order progressive `iter_a3_stream_events`.
  - Wired `hybrid_strategy` (`legacy_hybrid` | `model_first_a3`) across `config.py`, `schemas/common.py`, `api/health.py`, `api/transliterate.py` (+ singleton `SarvamClient` HTTP reuse + `POST /api/transliterate/stream`), and `api/page.py` (shared Text/Page parity!).
- **Frontend**: native `fetch` SSE reader (`services/api.ts`), cancellation & stale-request guard (`useTransliteration.ts`), truthful progress & progressive sher preview (`LoadingState.tsx`), honest `"line-level contextual reading"` footer (`ReadingView.tsx`).
- **Verification**: offline `pytest` **`235 passed, 1 deselected`** (incl. 7 new tests in `test_m10_a3_production.py`: 1/2/5/10/mixed shers, `<100ms` warm cache, singleflight coalescing, out-of-order `B5` ordering + SSE, partial 429 preservation, selective malformed repair, OCR segmentation validation, Text/Page parity, rollback/offline intact). Simulated `B5` beat `B0`–`B4` on combined total + `ttfb_sher` latency (`<0.5ms` validation/render overhead).

## Completed (Model-First Live Decisive Run — `₹1.442017` ex-GST, zero private data)
- `deepseekv4.1-flash-1017` over 14 public-safe synthetic cases (`docs/model_first_live_results.md`):
  - **`A3`** *(expert prompt + full ghazal context, 0-shot dual-script)*: **`7/14` exact both**, **`115/120` Deva (`95.8%`)**, **`111/120` Rom (`92.5%`)**, **`8/8` homographs**, `0` validation/unresolved/cross-script errors, `14` calls, `17.38s`, **`₹0.1502` (-61.9% cheaper vs `A0`)**! Remaining diffs are editorial spelling (`जब़ीं`/`जबीं`, `वो`/`वह`, optional Roman dots).
  - `A0` *(frozen hybrid)*: `0/14` exact both, `80/120` Deva, `80/120` Rom, `6/8` homographs, `67` calls, `26.30s`, `₹0.3940` (exposed dictionary leaks like `आ equivalent स मान` / `alif madda sīn mān`, `शकुन`, `चिली`, `जिन्न`/`jin`, `अस्सी ग़म`, `हो -गी`).
  - `A5` *(open-vocab split spans + boundary codes)*: `3/14` exact both, `66/120` Deva, `64/120` Rom, `2` `duplicate_izafat_connector` errors (caught by deterministic validators), `₹0.4508` → rejected.
- Cumulative M0–Model-First spend: **`₹13.279878` ex-GST** (1.2% of 1,100 credits).

## Completed (Model-First Experimental Pathway — offline, `₹0.00` spend, lexical freeze)
- **Audited frozen `A0` failure chain** (line-verified, zero guesswork): single-candidate dict lock (`compact_selector.py:130`), 0-candidate-only L3 trigger (`hybrid_pipeline.py:567`), single-misra phrase selector input with hard-coded `use_paraphrase_instruction=False` and `COMPOUND` dropped on multi-boundary windows (`hybrid_pipeline.py:706–715`), mid-ghazal contrastive cap exhaustion (`max_document_contrastive_calls=24`), locked whitespace tokenisation (no `1:many`/`many:1` OCR repair), `cand[0]` fallback default, and **zero active few-shot retrieval**.
- **Built isolated experimental suite** (disabled-by-default flag; zero production activation; zero dictionary edits):
  - `backend/app/schemas/model_first.py` (compact `A0`–`A7` Pydantic v2 schemas + JSON schemas).
  - `backend/app/engine/model_first_prompts.py` (expert literary/Persian-grammar prompts, internal prose-order analysis, zero CoT requests, zero fixture leakage, 3 independently authored `A7` contrastive patterns).
  - `backend/app/engine/model_first_validators.py` (`1:1`/`1:many`/`many:1` span alignment, script contamination, cross-script connector parity, duplicate Izāfat, orphan hyphens, Atf without written `و`, `A4` deterministic `render_vocalised_token` hook, bounded targeted repair payloads).
  - `backend/app/engine/model_first_engine.py` (`A0` read-only baseline + `A1`–`A7` isolated engine, bounded repair, honest `partial`/`failed` reporting).
  - `evaluation/experiments/model_first_regression_suite.json` (14 independently authored synthetic cases across homographs, morphology, OCR segmentation, and grammar).
  - `scripts/run_model_first_experiments.py` (`--dry-run` default budget estimator & raw-denominator scorer).
  - `backend/tests/test_model_first.py` (10 offline mocked tests incl. prompt-leakage guard).
  - `docs/model_first_architecture_comparison.md` (audit, `A0`–`A7` comparison, dry-run INR cost table, `~₹1.30` decisive live plan, staged rollback plan).

## Completed (M9.6.3 → M12 — offline release prep, `₹0.00` spend)
- **M9.6.3 Production Engine Repairs**:
  - Created shared couplet-preserving orchestrator `backend/app/engine/poetry_orchestrator.py` used by both `POST /api/transliterate` and `POST /api/page/transliterate` (removed 99 lines of duplicated chunker logic in `page.py`, kept `pipeline_fn` hook for monkeypatched tests, globally unique `L{n}`/`token_id`/`boundary_id` rekeying, blank-line preservation, fair per-chunk + `max_document_contrastive_calls=24` budget cap, `prosody_check` + `diagnostics` forwarding for `mode="diagnostic"`).
  - Wired `enable_morph_candidates`, `dedupe_canonical_roman`, and `use_cache` end-to-end through `config.py`, `hybrid_pipeline.py`, `api/transliterate.py`, and `api/page.py`.
  - Fixed cross-line `l3_decision_cache` collision (`compute_context_fingerprint(..., line_id=tok.line_id)`) and `use_cache=False` write leak in `unknown_resolver.py` (cold-cache runs perform zero reads and zero writes).
  - Verified local SQLite DBs read-only (original untouched as rollback): `lexicon.sqlite3` (`13,824` rows: `110 L1:A`, `8,513 L2:A`, `5,201 L2:B`, `83` legacy cache) vs `lexicon_m9_6_2.sqlite3` (`13,871` rows: `120 L1:A`, `8,447 L2:A`, `5,237 L2:B`, `67 L2:C` quarantined, `0` legacy cache).
- **M9.7 / M10 Offline Tests**: Added `backend/tests/test_m9_6_3_orchestration.py` (Text/Page/single-couplet parity, `enable_morph` propagation, standalone misra, budget cap, cross-line cache isolation + `use_cache=False` no-write, shared-renderer-bug proof, and offline synthetic linguistic matrix incl. explicit silent-he Izāfat, compound, conservative bare `و`, aspirated/nasal, `رائیگاں`, and Persian plural `ہائے`). Offline backend suite: **`218 passed, 1 deselected`**.
- **M10.5 Frontend Literary UX Polish**: Refined `UrduInput.tsx` (calm serif intro `"Read Urdu poetry in the script you know."`, clearer Offline vs AI Hybrid helper text, highlighted `Try an Example`, inline `Upload a page` switch), `AnnotatedLine.tsx` (plain-language evidence/source explanations instead of raw internal tags), `ReadingView.tsx` (readable `curated`/`dictionary`/`fallback` footer), and `PageExport.tsx` (explicit `dir="ltr"` + screen-reader copy announcement; HTML escaping preserved).
- **M11 & M12 Release Prep**: Clean-checkout `git archive HEAD` zip verified (zero `.env`/`data/private/`/`local_cache/`): Ruff `All checks passed!`, `91 files already formatted`, `pytest` **`216 passed, 2 skipped, 1 deselected`**. Headless Chrome visual QA captured 10 public-safe screenshots (`1440px`, `1280px`, `768px`, true iframe-framed `390px` & `360px`, light/dark, ghazal, interlinear annotations, Page Mode) — `ov=false`, `leak=false`; refined `.harf-tok-uncertain` from boxy wavy highlight to calm dotted underline + tightened `.harf-conn-btn` inline padding (`index.css`, rebuilt `288.09 kB`). Created `docs/release_readiness.md` (release summary, PowerShell startup commands, 2-minute demo storyboard, natural English voiceover script, copy-ready short/detailed descriptions, final submission checklist). Updated `README.md`, `docs/architecture.md`, `docs/roadmap.md`, `docs/decision_log.md` (`D049`–`D051`).

## Completed (M9.6.2 — local commit `3c83c02`, `₹0.00` spend)
- **Production defects repaired** (zero private verses hardcoded, original `local_cache/lexicon.sqlite3` untouched for rollback):
  - **Roman `U+0360` normalisation** (`roman_normalizer.py`, `import_lexicon.py`): maps `m͠ai`→`maiñ`, `h͠ai`→`haiñ`, `bha͠ucāl*`→`bhauñchāl*`.
  - **Tier C quarantine in replacement DB** (`scripts/import_lexicon.py --out-db local_cache/lexicon_m9_6_2.sqlite3`): `67` quarantined (`43` `character`, `21` `leading_hyphen_suffix`, `1` `symbol`, `1` digit `۰`, `1` `کیا`→`kaun`); **all `125` real Urdu number words preserved!** Total: `13,871` (`120` `L1` + `8,447` `L2:A` + `5,237` `L2:B` + `67` `L2:C`).
  - **Curated `L1` seed (`110 → 120`)** (`seed_urdu_lexicon.json`): added `جن` (`jin`+`jinn`), `واں` (`vāñ`), `گر` (`gar`+`gir`), `ملال`, `رائیگاں`, `گا`/`گی`/`گے`.
  - **Renderer fixes** (`renderer.py`): `ئی` single-`ई` advance `i += 2` (fixes `رائیگاں`/`آئینے`/`کوئی`/`گئی`/`نئی`), extended native halant suppression to `-nā`/`-nī`/`-ne` (`کَرْنے`→`करने`, `تُھوکْنی`→`थूकनी`; Perso-Arabic clusters untouched), skipped dummy initial `ا` before explicit short vowel (`اَسْماء`→`अस्मा`).
  - **Feature-flagged safe morphology & canonical Roman dedupe** (`candidates.py`, `config.py`): `enable_morph_candidates: bool = False`, `dedupe_canonical_roman: bool = False` (recovers `سلاخیں` → `salāḳheñ`/`सलाख़ें` with nuqta!).
  - **Context-safe v2 L3 cache** (`lexical_store.py`, `unknown_resolver.py`): `l3_candidate_cache` (multi-reading, versioned, `review_status='unreviewed'`) + `l3_decision_cache` (SHA-256 context fingerprint + `token_position`, `use_cache=False` eval isolation, non-destructive `legacy_unverified` migration). Verified same-line `ہوا`×2 → **`0` collisions**!
- **Controlled `P0`–`P5` (`example_bank`, `9,700` scored `1:1` tokens, `571` unscorable)**:
  - `P0` (frozen DB): usable `80.88%` (`7,845`), both-script oracle `67.02%` (`6,501`), mean cands `1.29`, pruning loss `0`.
  - `P1`+`P2` (new DB + renderer): usable `80.72%` (`7,830`), both-script oracle **`67.13%` (`6,512`, `+11`)**.
  - `P3` (+ safe morph flag): usable **`84.55%` (`8,201`, `+3.67` pts)**, both-script oracle **`68.29%` (`6,624`, `+1.27` pts)**, unknown `1,855 → 1,499`.
  - `P5` (+ canon dedupe): same **`84.55%` / `68.29%`**, mean cands **`1.22`**, pruning loss **`0`**, invalid **`0`**.
- **M9.6.1 orchestration status**: Not run as a separate milestone; `backend/app/api/page.py` already has `page_chunk_max_lines=2`, sequential execution, pacing, and partial-failure preservation.
- **`Harf104.xlsx`**: Checked all 3 allowed paths — **absent**.
- **Docs**: `docs/m9_6_2_{production_repairs,cache_design,before_after,error_analysis}.md`, `D046`–`D048`.

## Completed (M9.6-D3 — local commit `cc4304a`, `₹0.00` spend)
- **Workbook audit**: `Harf71.xlsx` verified (`71` total, all `Pending` / `API allowed: False`). **`Harf104.xlsx` NOT present on disk** at `data/private/Harf104.xlsx`; structural duplicate audit ran on matching 104-row `discovery_review_queue.tsv`, confirming ranks `41, 43, 44, 45` duplicate `Harf71.xlsx`, rank `86` is `2:1`, rank `91` is `atf_fold` (`و`).
- **Production lexicon integrity** (read-only `?mode=ro`, `13,824` rows = `110` `L1:A` + `8,513` `L2:A` + `5,201` `L2:B`; `215` MWEs; `83` unused `l3_fallback_cache` rows):
  - Empty `devanagari`: `5,773` (`5,201` `L2:B` **intentional** per `import_lexicon.py:222`, `572` `L2:A`), missing `roman`: `9`, **genuinely unusable at runtime: `5` non-word symbols (`۰`, `ع`, `ۓ`, `؃`, `ؠ`)** — `0` real Urdu words unusable!
  - Targeted 15-word defects verified: `کیا` bad L2:B `kaun`, `جن` missing relative `jin` (both `जिन्न`), `واں` leading `-`, `رائیگاں` renderer doubles `ई` (`राईईगाँ`), `ملال`/`گر`/`سلاخیں`/`گا` missing from L1/L2.
- **Oracle recall & isolated in-memory experiments** (`example_bank`, `9,700` scored `1:1` tokens, `571` unscorable):
  - `exp_l0_frozen`: usable `80.88%` (`7,845`), both-script canon oracle **`66.73%` (`6,473`)**, **`pruning_loss = 0`** (`median rank = 1`).
  - `exp_l1_recover_deva`: `66.73%` (`0` gain vs runtime rendering).
  - `exp_l2_safe_morph`: usable **`84.65%` (`8,211`, `+3.77` pts)**, both-script oracle **`67.85%` (`+1.12` pts)** — generalisable, zero API cost!
  - `exp_l3_provisional_overlay` *(IN-SAMPLE)*: `88.34%` / `71.39%`; `exp_l4_dedupe_unpruned` *(IN-SAMPLE)*: mean cands `1.34 → 1.23`.
- **Morphology**: All `87 / 87` future markers (`گے`: `60`, `گی`: `14`, `گا`: `13`) align `2:1`; keep source tokens immutable and render joined at boundary layer.
- **Discovery Queue v2** (`data/private/harf_memory_v2/discovery_review_queue_v2.tsv`): **`100 / 100`** (`0` shortfalls: `40` implicit Izāfat, `15` chained, `25` hard negative, `10` before postposition, `10` compound-vs-Izāfat; `53` poems, `100` distinct heads, `0` overlaps w/ `Harf71.xlsx`, all `Pending` / `false` / `true`).
- **Retrieval `R0`–`R5` (`22` queries, `0` leaks)**: `R0_random` (`pos=63.6%`, `postp=63.6%`), `R1_exact_head` (`0/22`), `R2_gram_no_lex` (`pos=71.6%`, `postp=95.5%`), **`R3_gram_full` (`pos=81.8%`, `postp=89.8%`)**, `R4_postp_boost` (`pos=76.1%`, `postp=95.5%`), `R5_morph_compat` (`pos=81.8%`, `postp=90.9%`).
- **Cache audit**: Confirmed `l3_fallback_cache` uses surface-only `PRIMARY KEY (lookup_key)` — cannot store 2 readings of `ہوا` in one line; no `review_status` column.
- **Tests & docs**: `test_m9_6_d3_integrity.py` (`16` synthetic tests) → Ruff clean, **`190 passed, 1 deselected`**; frontend lint/tests/typecheck/build re-verified; docs `docs/m9_6_d3_{lexicon_integrity,lexical_experiments,memory_refinement,cache_audit}.md`, `D043`–`D045`.

## Completed (M9.6-D2 — local commit `6f7e6e4`, `₹0.00` spend)
- **Prototype audit & reproduction** (`scripts/harf_memory/harf_memory.py`, `test_memory.py` `10/10` pass):
  - Audited zero-network, safe exclusive write under `data/private/`, fail-closed `api_permitted is False`; flagged default filename mismatch (`Harf_AI_Review.xlsx` vs actual **`data/private/Harf71.xlsx`**, SHA-256 `29FCB71A...A8804`), lack of duplicate-cluster exclusion, exact-head bottleneck, `key()` diacritic stripping, and `Pending`-allowed offline guard.
  - Exact bit-for-bit reproduction into gitignored `data/private/harf_memory_v1/`: `23` lexical forms, `24` readings, `20` word examples (`20/20` contrast hits), `22` boundary examples (`0/22` contrast hits), `6` excluded (`2` Word gaps, `4` Pronunciation), `22` labels needing ≥ 2 poems. All `71/71` workbook rows remain `Pending` / `API allowed: False`.
- **Production candidate coverage (read-only `L1`/`L2`, no `l3_fallback_cache`)**:
  - `16/20` pronunciation examples (`تو`, `میں`, `کیا`, `ہوا`) exist exact in both scripts (selection errors, not missing entries).
  - **`4/20` (`کھلا`) exist in `L2 Tier B` Roman (`khilā`/`khulā`) with empty `devanagari` (`""`)!**
  - `23/23` provisional gap forms (`24/24` readings) are genuinely absent from `L1`/`L2`.
- **Grammatical similarity retrieval** (`evaluation/grammatical_retrieval.py`, strict poem/cluster/bank exclusion, `0` leaks):
  - `exact_head`: `0/22` contrast hits; `gram_no_lex`: `22/22` (`pos_left=71.6%`, `etym_left=45.5%`); **`gram_full`** (+ read-only POS/etymology): **`22/22` (`4.0` distinct heads/poems, `exp=100%`, `end=100%`, `pos_left=81.8%`, `etym_left=72.7%`, `0` leaks)**. *(Coverage ≠ linguistic accuracy.)*
- **Bank-only discovery & queue** (`scripts/analyze_m9_6_d2.py`): `341` positive Izāfat, `495` hard-negative Izāfat, `ہوا`/`میں`/`کیا`/`تو`/`اسے`/`گر` have 2 labels (`کھلے`: 1 label, `کھلا`: 0 left) → `discovery_review_queue.tsv` (`104` rows, all `Pending` / `false` / `true`).
- **Tests & docs**: `test_grammatical_retrieval.py` (`7` synthetic tests) → Ruff clean, **`174 passed, 1 deselected`**; docs `docs/m9_6_d2_memory_integration.md`, `docs/m9_6_d2_retrieval_experiments.md`, `D041`–`D042`.

## Completed (M9.6-D1 — local commit `da0ebcc`, `₹0.00` spend)
- **Monotonic 3-script DP aligner** (`evaluation/corpus_alignment.py`, evaluation-only, zero LLM calls, zero `zip()`): `1:1`, `1:2`, `2:1`, `atf_fold`, `skip_src`/`skip_tgt`, explicit abstention statuses.
- **Offline corpus audit** (`scripts/audit_rekhta_corpus.py`, read-only SQLite URI `?mode=ro`, `l3_fallback_cache` never queried, zero source modifications) over gitignored `data/private/rekhta_review/`:
  - **Structure**: `144` ghazals · `883` couplets · `1,766` aligned lines (`138` Irfan Siddiqi, `5` Shakeb Jalali w/ blank raw `poet_slug` defect flagged, `1` Ahmad Mushtaq); `0` missing/empty/contaminated/bad-URL/ordering/bundle issues; `1` exact dup poem + `2` near-dup pairs (`3` clusters merged in planning split); `1,766/1,766` remain `pending` / `api_permitted: False` / `unassigned`.
  - **Lexical coverage**: `15,302` Urdu tokens (`2,658` unique norm); L1 `34.96%`, Tier A `73.73%`, Tier B-only `6.22%`, combined **`79.95%`**, morph-reachable **`84.09%`** (`2,434` unk / `1,021` unique; top-250 unk theoretical ceiling `90.00%` / `94.14%` w/ morph).
  - **Alignment**: **`1,729/1,766 (97.90%)`** `structurally_aligned`, `15,298/15,302 (99.97%)` source tokens aligned both scripts, `28` `manual_review_required`, `7` `partial_alignment`, `2` `ambiguous_alignment`, `0` `failed_alignment`, `8` cross-script connector disagreement lines.
  - **Connectors & conventions**: `-e-`/`-ए-` `543/543`, `-o-`/`-ओ-` `84/84`, compounds `245/241`, explicit silent-he Izāfat `59/59`; reference Roman uses `T` (`242`)/`D` (`70`) and mixed `ā`/`aa` (`4,130`/`838`).
  - **Review artifacts**: All 9 UTF-8-BOM Excel TSV sheets under gitignored `data/private/rekhta_analysis/review/` (`00_prioritised_review_queue_100.tsv` + `01`–`08`, all `pending` / `false`).
- **Tests**: `evaluation/tests/test_corpus_alignment.py` (20 synthetic tests, zero private excerpts) → Ruff clean, **`167 passed, 1 deselected`**.
- **Docs created**: `docs/rekhta_corpus_audit.md`, `docs/rekhta_alignment_feasibility.md`, `docs/linguistic_memory_feasibility.md` (aggregate stats only, zero private verses). **`scan_04.png` completely untouched.**

## Completed (Checkpoint 2 Release Prep — `c561767`, `bfaf67b`, pushed `db9fe0e`)
- Public-safe high-res Nastaliq demo input generated from `dev_sher.json` (`demo_assets/harf_demo_dev_sher.png`, `1280×720`, zero expected transliterations).
- Removed raw model identifiers from all user-facing frontend components (`ReadingView.tsx`, `UrduInput.tsx`, `PageWorkspace.tsx`): displays `AI Hybrid · Powered by Sarvam Token Factory`, `Offline · Local processing`, `AI Hybrid · Partial result`, and clean Sarvam AI disclosure while preserving accurate technical attribution in backend & `README.md`.
- Updated `README.md` with Text Mode, Page Mode, Sarvam integrations, M9.6 human-reviewed development results, setup/env variable names, and limitations.
- Verified live Page Mode (Document AI + AI Hybrid) and Text Mode (AI Hybrid + highlights) on `http://localhost:5173/` with zero console errors.

## Completed (M9.6 — local commit `2933cec`)
- **Diagnosed M9.5 Izāfat F1 disagreement (`0.6154` vs `0.7692`)**: Confirmed as a **string-keying bug in `evaluate_m9_5.py`**, NOT a cross-script IR error. Built 3-layer source-aligned evaluator (`scripts/evaluate_m9_6.py`: Layer A source-slot boundaries, Layer B rendering fidelity, Layer C editorial exactness + edit distances). Both scripts match **32/32 (`100%`)** on every connector type (`0` cross-script slot mismatches, `0` unscorable lines).
- **Verified reference link counts (`gold_v1.jsonl`, 32 poetic lines)**: `12` Izāfat & `5` Atf in **both** scripts. Corrected historical `R0` Izāfat F1 = `0.8889` (`12/3/0`), `B0` = `0.9231` (`12/2/0`).
- **Source-addressed `b` dict (`B1`, `compact_selector.py`)** (backwards compatible with positional lists; never guesses positions when keys are invalid/missing) + `l3_fallback_cache` isolation verified.
- **`B1` results (32 human-reviewed dev lines / 16 couplets, `₹0.879398` ex-GST)**:
  - **`hybrid_ok`: `15/16 (93.8%)`**, `hybrid_failed`: `0`, **`invalid_r` / `invalid_b`: `0 / 0` (100% eliminated)**, repeatability pass 2: **`3/3 (100% exact D & R)`**.
  - **Layer A**: Izāfat **`TP=12, FP=1, FN=0, P=0.9231, R=1.0000, F1=0.9600`**, Atf **`5/5 (F1=1.0000)`** (both scripts identical!).
  - **Layer C**: Deva exact **`26/32 (81.3%)`**, Rom **`22/32 (68.8%)`**, Both **`19/32 (59.4%)`**, sher exact **`11/7/6` of 16**, `CER_dev=0.0077`, `CER_rom=0.0128`, corrections/100w **`2.23` Deva / `3.72` Rom**.
  - Regressions fixed: `scan_01_L03` & `scan_03_L05` both `(True, True, 'hybrid_ok')`. Only 1 remaining Izāfat FP (`scan_01_L04`).
- **Pre-holdout assets**: blank A/B/C/D recitation template (`data/private/m9_page_review/recitation_review_template.tsv`, gitignored) + frozen reserved-page script (`scripts/run_reserved_page_eval.py`, `docs/reserved_page_protocol.md`). **`scan_04.png` completely untouched.**
- Docs created/updated: `docs/m9_6_reliability_results.md`, `docs/reserved_page_protocol.md`, `PROJECT_STATE.md`, `docs/decision_log.md` (`D037`–`D038`), `docs/budget.md`.

## Completed (M9.5 — local commit `ce1017a`)
- **Owner-reviewed reference frozen** (`scripts/import_m9_review.py` → gitignored `data/private/m9_page_review/gold_v1.jsonl`): `33` rows (`32` poetic lines / `16` couplets + `1` dedication on `scan_02_L01`), workbook SHA-256 `2c315adbfcf4622f690b9ee529e4d92e9b249cc1249c46802b5fa8f1fdaf8a29` (preserved unmodified). **`scan_04.png` remained strictly reserved.**
- **OCR vs owner-approved Urdu (Doc AI `P0`)**: `CER_strict = 0.0026 (0.26%)`, `WER_strict = 0.0108 (1.08%)`, `31/33 (93.9%)` exact lines, `33/33` reading order (only 2 changed lines: 1 split shift, 1 dot confusion).
- **Root-cause fixes (zero hardcoded phrases)**:
  - Source-aware idempotent Roman canonicaliser (`backend/app/linguistics/roman_normalizer.py`), wired into `candidates.py` and `renderers.py` (**non-canonical Roman: `13 → 0`**).
  - Natural Devanagari phonological rules in `backend/app/linguistics/renderer.py` (`रहती`, `रहता`, `बोलती`, `चाहती`, `ठहरती`, `फिर`, `बयाँ`; genuine Perso-Arabic conjuncts `फ़स्ल`/`हिज्र`/`उम्र`/`ज़ुल्फ़`/`इश्क़` preserved) + vowel-final Izāfat dedup in `renderers.py` (`sadā-e-dil` / `सदा-ए-दिल`).
  - Added 13 single-word L1 poetic homographs/spellings (`110` L1 + `13,714` L2 intact in SQLite).
  - Source-addressed `r` dict + auto-lock for 1-candidate tokens in `compact_selector.py` + explicit `degraded_reasons` in `hybrid_pipeline.py` (**`invalid_r_length`: `4/16 → 0/16`**, **`out_of_range_r_index`: `2 → 0`**, **degraded chunks: `4/17 → 2/16`**).
  - Non-destructive OCR diagnostics (`backend/app/ocr/ocr_review.py`: boundary shift suggester caught `scan_01` line 7 `shift=2`, dot confusion flagger, optional Radif consistency detector) + top-of-page dedication classifier (`layout.py` caught `scan_02` dedication cleanly).
- **Controlled `R0 → R3.1` jump (32 human-reviewed dev lines)**:
  - Devanagari exact lines: `9/32 (28.1%)` → **`24/32 (75.0%)`**; sher exact: `2/16` → **`10/16`**.
  - Roman exact lines: `8/32 (25.0%)` → **`20/32 (62.5%)`**; sher exact: `0/16` → **`6/16`**.
  - BOTH exact lines: `3/32 (9.4%)` → **`17/32 (53.1%)`**; sher exact: `0/16` → **`5/16`**.
  - Corrections / 100 words: Deva **`14.13 → 2.97 (-79.0%)`**, Rom **`14.50 → 4.46 (-69.2%)`**.
  - Izāfat F1: Deva `0.5185 → 0.6154`, Rom `0.5926 → 0.7692`.
  - M9.5 live spend: **`₹1.405912` ex-GST** (7.0% of ₹20.00 cap; cumulative M0–M9.5: **`₹10.958463`**).
- **Verification**: Ruff clean, `pytest -q` **143 passed, 1 deselected**, ESLint clean, Vitest **8 passed**, `tsc --noEmit && vite build` clean (`286.83 kB`).
- Docs created/updated: `docs/m9_5_quality_baseline.md`, `docs/m9_5_error_analysis.md`, `docs/m9_5_results.md`, `docs/harf_transliteration_standard.md`, `PROJECT_STATE.md`, `README.md`, `docs/decision_log.md` (`D034`–`D036`), `docs/budget.md`, `docs/architecture.md`.

## Completed (M9 — local commit `3623c58`)
- **OCR feasibility & local baseline** (`docs/m9_ocr_feasibility.md`):
  - Verified `sarvamai==0.1.52` `client.doc_ai` live (`POST /doc-ai/v1/job/parse`, `ur-IN`, `json`, ₹0.50/page ex-GST); caught & fixed two real SDK quirks (`TEXT_LAYOUT_REQUIRES_DIGITAL_TEXT` → omit `text_layout=True`; `UNKNOWN_INCLUDE` → omit `include="boxes"`).
  - Installed `pillow==13.0.0` + `python-multipart==0.0.37`; downloaded official `tessdata_best` `urd.traineddata` (Apache 2.0, `7,994,323` bytes, SHA-256 `65AF3F6E50A3C3DF15D7B405AAB5D467E53433207745C8F5BE5B8FF1A58A67C8`) to gitignored `local_cache/tessdata/`; fixed custom `--tessdata-dir` TSV quirk using `-c tessedit_create_tsv=1`.
  - Documented `UTRNet` (`CC BY-NC-SA 4.0`, heavy PyTorch/GPU) as infeasible/skipped for MVP.
- **OCR & page backend** (`backend/app/ocr/{schemas,base,preprocessing,sarvam_document_ai,tesseract_local,layout,evaluation}.py`, `backend/app/api/page.py`, `backend/app/config.py`, `backend/app/api/health.py`):
  - Safe PNG/JPEG magic-byte/size/dimension validation; deterministic Pillow `P0`–`P5` preprocessing; non-destructive poetry layout reconstruction (`block_grouped_couplets`, `non_poetry_elements_flagged`); `ALLOW_DOCUMENT_OCR` default `false` in committed config (enabled only locally in gitignored `.env`); `/api/ocr/extract` + sequential couplet-aware `/api/page/transliterate` (`max_lines=2`, partial chunk failure recovery).
- **Authorised scan runs & evaluation** (`scripts/run_m9_scans.py`, `docs/m9_ocr_results.md`, `docs/m9_error_analysis.md`; **`scan_04.png` hard-blocked & untouched**):
  - `scan_03.png` Tesseract sweep (`psm=6`/`4`, `P0`–`P5`): `P0` best (`267 chars, 71 words, 11 lines, 50.71% conf`); `P2`/`P3`/`P4` degraded accuracy.
  - Sarvam Document AI `P0` vs `P2` on `scan_03.png`: **100% byte-identical** (`339 chars, 78 words, 10 lines, 5 couplet blocks`, 2.65s, ₹0.50). Processed `scan_01` (12 lines, 1 block) & `scan_02` (11 lines, 1 block) with `P0`.
  - Tesseract `P0` vs Doc AI `P0`: `CER_norm` `0.4012` / `0.5401` / `0.4496` (`WER_norm` `0.8333` / `0.8462` / `0.8229`). Note: human OCR ground truth review pending.
  - **Couplet-sized chunking discovery (frozen M8 untouched)**: shifting page chunker `max_lines=6 → 2` lifted `hybrid_ok` from **`1/7 (14.3%)` → `13/17 (76.5%)`**, cut `hybrid_failed` from **`1` → `0`**, and cut unresolved tokens from **`2` → `0`** across 33 poetry lines!
  - Local gitignored review artifacts generated under `data/private/m9_page_review/` (`page_review_sheet.tsv` UTF-8-BOM + `comparison_report.html`).
  - M9 spend: **`₹3.946732` ex-GST** (cap: ₹25.00; cumulative M0–M9: **`₹9.552551`**).
- **Frontend Page Mode** (`frontend/src/features/page/{PageWorkspace,PageUpload,EditableTranscription,PageExport}.tsx`, header `Text`/`Page` switch):
  - Preserves Text mode & M7 Recommended Blend design system. Supports upload validation, image preview (zero auto-upload), Sarvam external-processing disclosure, side-by-side editable RTL Nastaliq (dynamic textarea height, `Reset to Raw OCR`), chunked transliteration, and Copy / UTF-8 `.txt` / Print-friendly `.html` export (zero poetry in `localStorage`).
  - Visual QA captured 6 public-safe screenshots via headless Chrome CDP over a permission-cleared synthetic `dev_sher.json` sample (never private scans).
- **Verification**: Ruff clean, `pytest -q` **106 passed, 1 deselected**, ESLint clean, Vitest **8 passed**, `tsc --noEmit && vite build` clean (`286.80 kB`).

## Completed (M8 — local commit `cd7155e`)
- **Linguistic research** (`docs/m8_izafat_linguistic_research.md`) + **110-case, 16-category Izāfat suite** (`evaluation/experiments/m8_izafat_suite.json`, provisional unreviewed, zero private `Harf_Reference` verses) + UTF-8-BOM **human review sheet** (`data/private/m8_review/izafat_review_sheet.tsv`, gitignored).
- **M8.3 Explicit orthographic evidence** (`unicode_utils.py`): `has_explicit_izafat_mark` now checks word-final `U+0650`, `ۂ`, `ۂ`, and `هٔ` only (rejecting internal zer like `کِتاب`); added `is_vowel_final_izafat_candidate()` and `is_persian_plural_izafat_token()`.
- **M8.5 Persian plural-plus-Izāfat (`ہائے → -hā-e- / -हा-ए-`)** (`persian_grammar.py`, wired in `hybrid_pipeline.py`): preserves all original source tokens, encodes `(left, ہائے)` as `COMPOUND` and `(ہائے, right)` as `IZAFAT` with rule candidate `हा`/`hā`; protects interjections (`ہائے رے قسمت`, `ہائے میں مر گیا`). Scored **`8/8 (100%)`** and **`5/5 (100%)`** on interjections!
- **M8.6–M8.9 Joint phrase selection & controlled ablations** (`phrase_selector.py`, `scripts/run_m8_experiments.py`, total M8 spend **`₹3.367324` ex-GST** — 6.7% of ₹50.00 cap):
  - `I0` (frozen M7.5 baseline): `62/110 (56.4%)`, `P=0.942`, `R=0.707`, `F1=0.807`, `PP=0/8`, `₹0.5330`.
  - **`I4` (selected production default)**: **`90/110 (81.8%)`**, **`P=0.962`**, **`R=0.815`**, **`F1=0.882`**, `chain=10/13`, **`PP=8/8`**, **`exp=7/7`**, **`₹0.3914` (-26.6% cheaper!)**.
  - `I6` (internal prose paraphrase): `90/110 (81.8%)`, **`P=0.974`**, `R=0.804`, `F1=0.881`, `FP=2`, `chain=8/13`, `₹0.5084`.
  - `I7` (batched 2nd-pass verifier): `90/110`, `F1=0.874`, `₹0.7340` → **rejected**.
  - 32-case model compare (`I6`): `deepseekv4.1-flash-1017` **`26/32 (F1=0.885)`** vs `sarvam-105b` `24/32 (F1=0.808)`.
- **Live production `POST /api/transliterate` verified (`I1`+`I2`+`I4`)**:
  - `dev_sher`: exact match, `hybrid_ok`, `6` calls, **`₹0.044754`**.
  - `REG01`: `hybrid_ok`, `7` calls, **`₹0.043294`** (`तद्बीर-ए-वह्शत` remains as honest FP).
  - `REG02`: **`ख़मीदन-हा-ए-चंग` (`khamīdan-hā-e-chang`) FIXED**, `8` calls, **`₹0.047882`** (`hybrid_degraded` due to `invalid_r_length:17!=18` safely recovered).
- **Verification**: Ruff clean (`58 files`), `pytest -q` **83 passed, 1 deselected**.
- Docs created/updated: `docs/m8_izafat_linguistic_research.md`, `docs/m8_izafat_results.md`, `docs/m8_izafat_error_analysis.md`, `PROJECT_STATE.md`, `docs/decision_log.md` (`D030`–`D031`), `docs/budget.md`, `docs/roadmap.md`, `docs/architecture.md`, `docs/linguistic_specification.md`.

## Completed (M7.5 — local commit `97e7ece`)
- **Root cause confirmed**: Local `.env` had `SARVAM_API_KEY` but lacked `ALLOW_LIVE_INFERENCE`, so `GET /api/health` returned `live_inference_enabled: false` and disabled `AI Hybrid` in the browser. Enabled `ALLOW_LIVE_INFERENCE=true` in local gitignored `.env` only (committed defaults/CI remain `false`).
- **Verified fixes**:
  - Added explicit `metadata["execution_status"]` (`offline`, `hybrid_ok`, `hybrid_degraded`, `hybrid_failed`) and forced `status="partial"` + honest UI warning banner on degraded/failed live runs (`hybrid_pipeline.py`, `ReadingView.tsx`, `types/api.ts`).
  - Defaulted UI mode to `AI Hybrid` when backend reports `live_inference_enabled: true` (never auto-submits, never overrides manual `Offline` choice; `App.tsx`).
  - Added `U+0658` (`ARABIC MARK NOON GHUNNA`) to `VOCALISATION_MARKS` (`unicode_utils.py`) to stop falsely rejecting valid L3 vocalisations like `چن٘گ`.
- **Direct API vs. Vite proxy & regression audit** (`docs/m7_5_hybrid_audit.md`, **`₹0.378405` ex-GST** — 7.6% of ₹5.00 ceiling; zero reference answers sent):
  - `dev_sher.json`: identical `200 OK`, `execution_status: "hybrid_ok"`, exact match, `₹0.057782` via both direct API and Vite proxy.
  - `REG01` (`hybrid` contrastive): nailed `सामान-ए-ऐश-ओ-जाह`, `हुआ (huā)`, `जाम-ए-ज़ुमुर्रुद`, `दाग़-ए-पलंग`, `tadbīr`, eliminated false `ने-ए-`!
  - `REG02` (`hybrid` contrastive): nailed `'असद'`, consecutive Izāfat `आहंग-ए-शौक़-ए-यार`, `चंग`/`chang`, eliminated false `भी-ए-`; remaining miss: `خمیدن ہائے چنگ` (`ख़मीदन हाय चंग` vs `ख़मीदन-हा-ए-चंग`).
  - Diagnosed `āxir`/`xālī`/`dāġ`/`'aiś` as raw upstream L2 Wiktionary/Kaikki Romanisation (Devanagari is accurate) and `tdbīr`/`ohsht`/`khmīdn`/`chng` as Offline OOV character fallback (resolved by L3 in Hybrid).
- **Verification**: Ruff clean, `pytest -q` **77 passed, 1 deselected**, ESLint clean, Vitest **6 passed**, `tsc --noEmit && vite build` clean.

## Completed (M7 — local commit `e0a5d90`)
- **Design exploration & skills**: Installed `frontend-design`, `web-design-guidelines`, and `vercel-react-best-practices` under `.agents/skills/` (`Safe / 0 alerts`) plus custom `harf-literary-design` skill. Built & visually reviewed 3 isolated design prototypes (9 screenshots); owner selected **Recommended Blend** (Design A warm ivory light default + Design C graphite dark mode + Stacked/Line-by-Line toggle + script visibility filter).
- **Phase 5 production API integration** (`config.py`, `schemas/common.py`, `api/health.py`, `api/transliterate.py`, `engine/hybrid_pipeline.py`):
  - Wired `enable_contrastive_boundary=True` (`R5_contrastive_ds`, `deepseekv4.1-flash-1017`) into `POST /api/transliterate` live `hybrid` mode!
  - Added safe capability fields to `GET /api/health` (`live_inference_enabled`, `hybrid_model`, `max_transliterate_chars`, `max_transliterate_lines`).
  - Added `include_diagnostics: bool = False` returning backend-driven `diagnostics.lines[].segments[]` (100% IR-aligned, zero regex guesswork!).
  - Verified live `POST /api/transliterate` (`dev_sher.json`, `contrastive_enabled: true`, **`₹0.057782` ex-GST**, exact match, 0 warnings, 0 leakage).
- **Phases 6–11 React 19 literary reading UI** (`frontend/src/`):
  - Warm ivory / burgundy light default + graphite / emerald dark mode synced via `<meta name="color-scheme">` + FOUC-prevention script.
  - RTL Urdu input (`Paste`, `Clear`, `Try an Example` — zero auto API calls, `Ctrl+Enter`), Offline vs AI Hybrid mode toggle with privacy notice, dynamic limits from `/api/health`.
  - Stacked & Line-by-Line (Interlinear) views, script filter (`All`/`Urdu`/`Devanagari`/`Roman`), font size `A−`/`100%`/`A+`/reset, independent Copy buttons, connector-only linguistic annotations (`-e-`/`-ए-`, `-`, `-o-`/`-ओ-`) + unresolved token underlines, RTL-safe explanation banner, explicit `Try Offline Instead` fallback on 503.
  - Only harmless preferences persisted in `localStorage` (**never** submitted poetry).
  - Visual refinement pass fixed: hid wavy underlines on model-resolved multi-candidate words, labeled Interlinear copy buttons, wrapped Urdu pairs in `dir="rtl"` in explanation panel, verified true dark mode (`m7_dark_mode.png`).
- **Verification**: Ruff clean, `pytest -q` **75 passed, 1 deselected**, ESLint clean, Vitest **5 passed**, `tsc --noEmit && vite build` clean.
- Docs created/updated: `docs/m7_design_system.md`, `PROJECT_STATE.md`, `README.md`, `docs/architecture.md`, `docs/decision_log.md` (`D027`–`D028`), `docs/budget.md`, `docs/roadmap.md`.

## Completed (M6 — local commit `3a80341`, docs pushed `f881eae`)
- **M6.1 Fallback preservation fix** (`compact_selector.py`, `hybrid_pipeline.py`): `r` and `b` validate independently; invalid `b` length or provider timeout NEVER degrades known lexical words to `E0` (verified live on `R1_sarvam105b`: `invalid_r_length:16!=17`, `invalid_b_length:16!=15` yet `status=complete` with all 17 L1/L2 words preserved).
- **M6.2 Provenance auditing & API diagnostics** (`hybrid_pipeline.py`, `api/transliterate.py`): tracks `selection_provenance` (`trusted_l1`, `open_l2_tier_a`, `open_l2_tier_b`, `model_selected`, `model_l3`, `morph_hint`, `fallback`, `unresolved`, `review_required`), cross-script consistency (`validate_cross_script_consistency`), and optional UI-safe `diagnostics` payload in `mode="diagnostic"` (backward compatible).
- **M6.3–M6.5 Tier B lexicon recovery, morphology & MWE index** (`lexical_store.py`, `morphology.py`, `mwe.py`, `scripts/import_lexicon.py`): expanded `local_cache/lexicon.sqlite3` from `8,623` → **`13,811` readings** (`97` L1 + `8,513` Tier A + `5,201` Tier B) + **`215` MWE phrases** (`169` compound, `40` Izāfat, `6` Atf). Private `Harf_Reference` aggregate coverage jumped: token **`71.52%` → `78.22%`** (`758/969`), unique **`55.86%` → `62.34%`** (`298/478`), plus **`39` morph-reachable tokens** (`82.25%` combined reach).
- **M6.6–M6.8 Contrastive boundary selection & `R0`–`R7` live ablations** (`contrastive_selector.py`, `scripts/run_m6_experiments.py`, **`₹0.669678` ex-GST** — 2.2% of ₹30.00 ceiling; zero private verses sent):
  - **`R5_contrastive_ds` (`deepseekv4.1-flash-1017`)** achieved an **exact match on `dev_sher.json`** (`kyā vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre / dekho to ho ā.īne meñ tum jumbish-e-lab ko`, ₹0.057782, 0 warnings, 0 hardcoded couplets).
  - **32-case contrastive suite** (`m6_boundary_suite.json`): `deepseekv4.1-flash-1017` **`29/32 (90.62%)`** `rot_0` / **`28/32 (87.50%)`** `rot_1` (`rot_agree=30/32`, `IZAFAT 13/13`, `SPACE 9/9`, `COMPOUND 3/6`); `sarvam-105b` `16/32` / `21/32` (`rot_agree=24/32`); `sarvam-prism` `21/32 (65.62%)` (`32/32` order-invariant, **`COMPOUND 0/6`**, 5 Izāfat FP on postpositions).
  - **`R4` on `dev_probes.json`**: `16/16 complete`, `0 unresolved`, `0 script leakage` (fixed `P01`, `P02`, `P05`; honest remaining errors: `P08` `ilm`→`alam`, `P12` L2 `xūn`→`ḳhūn`).
- **M6.9 Clean-room known-Bahr DP matcher** (`prosody.py`): optional P2 feasibility check; zero GPL-3.0 code vendored.
- Docs created/updated: `docs/m6_boundary_results.md`, `docs/m6_error_analysis.md`, `docs/m6_prosody_feasibility.md`, `docs/lexicon_integration.md`, `docs/decision_log.md` (`D024`–`D026`), `docs/budget.md`, `docs/architecture.md`, `docs/roadmap.md`, `README.md`.

## Completed (M5 — local commit `788e758`)
- Downloaded & imported `qmmughal/urdu-open-lexicon` (`CC BY-SA 4.0`, pinned `e5aa30a90211fdb46e4ed7145e5a12215b1eedb2`, `3.42 MB` raw in gitignored `data/raw/`) via `scripts/import_lexicon.py` into SQLite (`local_cache/lexicon.sqlite3`, **`8,623` clean readings**: `97` L1 + `8,526` L2; isolated `l3_fallback_cache`).
- Private `Harf_Reference` aggregate coverage jumped: token **`33.85%` → `71.52%`** (`328` → `693/969`), unique **`10.88%` → `55.86%`** (`52` → `267/478`), unknown cut `641` → `276` (`426` → `211` unique).
- Implemented three-level store (`lexical_store.py`), IR-compatible candidate generator (`candidates.py`), compact `{"r":[...],"b":[...]}` contextual selector (`compact_selector.py`), bounded L3 unknown-word fallback (`unknown_resolver.py`), independent dual-script deterministic renderers (`renderers.py`), integrated pipeline (`hybrid_pipeline.py`), and **`POST /api/transliterate`** FastAPI endpoint (`backend/app/api/transliterate.py`).
- Executed controlled live `H0`–`H4` + 12-case Prism order-sensitivity experiments (`92` calls, **`₹0.404352` ex-GST** — 1.6% of ₹25.00 ceiling; zero private data transmitted):
  - `H2`/`H4` (`deepseekv4.1-flash-1017`): **`16/16 (100%)` valid compact JSON**, **`0` script leakage**, `H4` **`16/16 complete`, `0` unresolved**.
  - `H1` (`sarvam-105b`): `13/16 (81.25%)` valid compact (`invalid_b_length:17!=15` on `dev_sher`).
  - `sarvam-prism` 12-case test: **`12/12` option-order invariant**, `7/12` accurate (`ATF` `3/3`, `IZAFAT` `2/3`, `SPACE` `2/3`, `COMPOUND` `0/3`) → kept experimental (`hybrid_prism`), disabled in default `hybrid` path (`D022`).
  - Remaining `dev_sher` error honestly recorded: `H2`/`H4` nailed every word pronunciation (`kyā vaj.h kaheñ ḳhūñ-shudan dil kī piyāre / dekho to ho ā.īne meñ tum jumbish lab ko`), missing only implicit Izāfat on `شدن دل` and `جنبش لب` (primary M6 fix: inject POS/etymology into compact boundary pairs).
- Docs created/updated: `docs/m5_hybrid_results.md`, `docs/m5_error_analysis.md`, `docs/lexicon_integration.md`, `docs/decision_log.md` (`D022`–`D023`), `docs/budget.md`, `docs/roadmap.md`, `docs/architecture.md`, `README.md`.

## Completed (M4 — local commit `5143769`)
- Pre-experiment M3 audit fix: `izafat_recall` now counts `UNRESOLVED` abstentions on gold-positive Izāfat as missed positives (`FN`); `izafat_selective_recall` reported separately (`D020`).
- Implemented linguistics core (`backend/app/linguistics/{unicode_utils,lexicon,char_map,renderer,vocalisation_validator}.py`) + 82-entry seed lexicon (`data/lexicon/seed_urdu_lexicon.json`).
- Offline aggregate lexicon coverage on private `Harf_Reference` (zero words exposed): **`33.85%` token / `10.88%` unique** (`328/969` tok, `52/478` unique, `83` ambiguous, `641` unknown) — proves real open-lexicon import is required in M5.
- Implemented common baseline engine (`backend/app/engine/{models,baselines}.py`: `E0`, `E1`, `E2`, `E3a`, `E3b`), budget-capped cache/ledger (`evaluation/experiments/budget_cache.py`), 16 original dev probes (`dev_probes.json`), and PowerShell CLI (`evaluation/run_baseline.py`).
- Executed controlled live Sarvam experiments (`64` calls, `₹0.712871` ex-GST — 7.1% of ₹10.00 ceiling; zero private verses transmitted):
  - `sarvam-105b` E2 leaked Perso-Arabic + Bengali script into Devanagari field (`dev_sher`).
  - `sarvam-105b` E3a/E3b nested `tokens[]+boundaries[]` JSON schema truncated (`30/64` calls `invalid_json`!).
  - **`deepseekv4.1-flash-1017` (Token Factory)**: 3/3 clean `ok`, 0 warnings, zero script leakage (`854 ms` on `dev_sher`, nailed `जुंबिश-ए-लब`/`jumbish-e-lab` and `क्या हुआ`/`kyā huā`).
  - **`sarvam-prism` (`POST /v2/systemone`)**: **4/4 clean `ok`, 3/4 zero-shot Urdu boundary decisions** (`IZAFAT`, `ATF`, `SPACE` right; `COMPOUND`→`SPACE`), **`~73–161 ms`, `~₹0.0005/call`!**
- Added docs: `docs/m4_baseline_results.md`, `docs/lexicon_integration.md`, `docs/m4_error_analysis.md`; recorded `D020`–`D021`.

## Completed (M3 — local commit `e3eeb69`)
- Provisional editorial standard documented in `docs/harf_transliteration_standard.md` (`1.0.0-provisional`, subject to owner review).
- Implemented typed HarfBench v1.0 schemas (`evaluation/schemas/dataset.py`, `evaluation/schemas/evaluation.py`), local private-reference adapter (`evaluation/adapters/private_reference.py`), UTF-8-BOM formula-safe TSV review workflow (`evaluation/adapters/review_workflow.py`), and poem-level duplicate/leakage auditor (`evaluation/adapters/splits.py`).
- Implemented deterministic 4-layer metrics engine (`evaluation/metrics/core.py`: Orthographic, Phonological, source-aligned Grammatical boundaries + confusion matrix, Structural integrity, Uncertainty/coverage) and timestamp-free JSON/Markdown reporting (`evaluation/reporting/report.py`).
- Implemented offline CLI (`evaluation/cli.py`: `validate`, `export-review`, `import-review`, `audit-splits`, `evaluate`).
- Created synthetic public demo fixtures (`evaluation/fixtures/`) and 15 comprehensive test functions covering all 28 required scenarios (`evaluation/tests/test_harfbench.py`).
- Generated gitignored private derived artefacts under `data/private/harfbench/` (`derived/harfbench_raw.json`, `reviews/review_sheet.tsv`). Original `data/private/Harf_Reference/` unchanged.
- Completed small public lexicon spot-check (Kaikki.org Urdu & `qmmughal/urdu-open-lexicon` metadata): confirmed useful IPA/etymology/homograph flags and inconsistent dictionary Romanisation.
- Zero live API calls (`₹0.00` spend), zero frontend changes, zero production transliteration engine code.

## Completed (M2 — local commit `88111ba`)
- Verified `data/private/Harf_Reference/` is ignored by `.gitignore:36:data/private/` and never staged/uploaded. Audited structure & aggregates locally: `114` unique lines, `57` ordered couplets, `20` standalone shers, `5` ghazals (`9/9/6/9/4`), `4` unpaired PNGs, `0` literal connector mismatches (`-e-`/`-ए-`: `61/61`, `-o-`/`-ओ-`: `12/12`). Qualitative inspection strictly limited to `S07`, `S09`, `G02-C05`, `G04-C02`.
- Formalised editorial policy in `docs/linguistic_specification.md` (four-layer separation, code-point span contract + JS UTF-16 note, preservation of case/dots/diacritics/hamza/takhallus, `aa↔ā`/`ii↔ī`/`uu↔ū` equivalence caveats, unresolved decisions list).
- Implemented minimal source-aligned Pydantic v2 IR schema in `backend/app/schemas/ir.py` (`CodePointSpan`, `PhonemicFeatures`, `ReadingCandidate`, `SourceToken`, `BoundaryLink`, `MisraIR`, `SherIR`, 5-class `BoundaryType`, traceable `connector_token_id`, cross-line link guard, Perso-Arabic leakage guard, optional metre).
- Added offline tests in `backend/tests/test_ir_schema.py` using synthetic author-created examples only (optional local aggregate check skips cleanly in CI).
- Verified public licence/provenance for `qmmughal/urdu-open-lexicon` (`CC BY-SA 4.0`, built from English Wiktionary/Kaikki + `urwiktionary`, ~190,548 rows) and `kaikki.org` (`CC BY-SA 4.0` / GFDL, attribution + Ylonen LREC 2022 citation). Bulk import deferred.
- Zero live API calls (`₹0.00` spend), zero UI changes, zero transliteration engine code yet.

## Completed (M1 — local commit `9191b3f`)
- Completed focused prior-art, lexicon, prosody, Sarvam product, routing, ablation, and HarfBench design suite under `docs/research/` (11 files, `README.md` + `01`–`10`), with **20 verified references** (2 explicitly labelled unverified leads).
- Zero live API calls executed during M1 (`₹0.00` new spend); zero production code or dependency changes; `data/fixtures/dev_sher.json` unchanged.
- Recorded decisions `D011`–`D014` in `docs/decision_log.md` and updated `AGENTS.md`, `README.md`, `docs/architecture.md`, `docs/research_plan.md`, `docs/evaluation_protocol.md`, `docs/budget.md`, and `docs/roadmap.md`.
- Key recommendations locked for M2: combined structured token + phonemic/orthographic IR with separate 5-class boundary enum (`SPACE`, `COMPOUND`, `IZAFAT`, `ATF`, `UNRESOLVED`), `qmmughal/urdu-open-lexicon` + Kaikki.org Urdu + CLE `UrduPhoneticInventory` as primary resources (verify raw card/licence before ingest), `sarvam-105b` JSON-schema selector (`reasoning_effort="none"` default), conditional `sarvam-prism` + `deepseekv4.1-flash-1017` / `glm5.3-flash` verification in M4, and GPL-3.0 warning against vendoring `aruuz-nigar`.

## Completed (M0 — pushed as `d1a49b6`)
- Git initialised on `main`, pushed to `https://github.com/ayushcode001/Harf.git` (`d1a49b661d2fd7f748d0e0cfde9b1d750f1d97cc`; GitHub Actions `CI` triggered).
- Security baseline: `.gitignore`, `.env.example`, `.env` verified present & ignored, `SecretStr` config, prompt-injection handling rule.
- Verified official Sarvam docs (`sarvam-105b`, Token Factory, `sarvam-prism` Decisions API, `/transliterate` lack of `ur-IN`).
- Python environment via `uv` (`.venv` + `uv.lock`) including `fastapi`, `pydantic-settings`, `httpx`, `regex`, `sarvamai==0.1.52`, `pytest`, `ruff`.
- Minimal backend: `config.py`, `schemas/common.py`, `api/health.py`, `main.py`, `providers/sarvam.py` (supports `reasoning_effort`, `finish_reason`, `reasoning_tokens`, `max_retries=0`, explicit timeout).
- Live `sarvam-105b` smoke test executed on `جنبش لب`: succeeded with `reasoning_effort="none"` (`87` in / `55` out / `0` reasoning, `finish_reason="stop"`, `563.72 ms`, est. `₹0.001621` ex-GST).
- UTF-8 development fixture: `data/fixtures/dev_sher.json` (exact verbatim strings).
- Minimal React 19 + TypeScript (`strict: true`) + Vite + Tailwind v4 + Lucide React frontend shell (migrated from Vue per D008), with ESLint, Vitest, and React Testing Library.
- Offline GitHub Actions CI workflow (`.github/workflows/ci.yml`).
- Four project-local skills under `.agents/skills/` + `AGENTS.md` + `docs/*`.
- `npm audit --omit=dev` verified **0 production vulnerabilities**; 5 dev-only advisories documented (D010; no `--force` applied); `esbuild@0.25.12` postinstall script skipped safely (native `@esbuild/win32-x64` binary present).
- Offline verification passing: `ruff check`, `ruff format --check`, `pytest` (16 passed, 1 live deselected), frontend `lint`, `test` (2 passed), `typecheck`, `build`.

## Remaining Issues / Notes from M0
- **`Harf_Hackathon_Guide.docx`**: Not found in workspace directory.
- **Dev-only npm advisories (5)**: `@vitest/mocker` (moderate), `parse5` ← `jsdom` (high), `tinypool` ← `vitest` (critical). Zero non-breaking fixes exist; fixes require breaking major upgrades (`vitest@5.1.2`, `jsdom@31.3.0`). Not shipped to production.
- **Raw LLM output limitation observed**: In the `sarvam-105b` smoke test, the model correctly identified Izāfat (`-e-`) but mixed Nastaliq into the Devanagari field and wrote `janbish` instead of `jumbish` — reinforcing why deterministic rendering + structured validation are needed in M5.
- **Not pushed yet**: M1–M5 commits await explicit user permission before pushing to GitHub.

## Confirmed Architecture Decisions
- Monorepo layout (`backend/`, `frontend/`, `data/`, `evaluation/`, `docs/`, `scripts/`, `.agents/skills/`).
- Shared pronunciation intermediate representation → deterministic Devanagari & Roman renderers (implemented in M2/M5, documented in `docs/architecture.md`).
- Official `sarvamai` SDK (`client.chat.completions_v2(...)`) for Chat Completions V2 (`POST https://api.sarvam.ai/v2/chat/completions`).
- Mocked offline tests by default; live tests gated behind `@pytest.mark.live`.

## Unresolved Technical Questions
1. Does `sarvam-prism` (`POST /v2/systemone`) support Perso-Arabic Urdu reliably (docs list English, 10 Indian languages, Hinglish)? Needs empirical check in M4.
2. Which Token Factory secondary model (`glm5.3-flash`, `deepseekv4.1-flash-1017`, `qwen38-27b`, etc.) is enabled on our Indus account and gives best cost/accuracy for Urdu phonology?
3. Final Romanisation & Devanagari diacritic conventions to formalise in M2 (`docs/linguistic_specification.md`).
4. Source licensing for M3 human-reviewed 30–50 sher dataset.

## Environment & Versions
- OS: Windows NT 10.0.26300.0
- Python: 3.12.16 (via `uv 0.13.17`)
- Node / npm: `v26.15.0` / `11.21.3`
- Git: `2.56.1.windows.2`
- Key Python pkgs: `fastapi 0.168.4`, `sarvamai 0.1.52`, `pydantic 2.14.4`, `pytest 9.2.0`, `ruff 0.17.8`

## Credit Usage
- Total available credits: **1,100** (note: hackathon website lists 1,000 base credits).
- Estimated spend so far: **₹11.837861 ex-GST** (M0: ₹0.015407; M1–M3: ₹0.00; M4: ₹0.712871; M5: ₹0.404352; M6: ₹0.669678; M7: ₹0.057782; M7.5: ₹0.378405; M8: ₹3.367324; M9: ₹3.946732; M9.5: ₹1.405912; **M9.6: ₹0.879398**; actual Indus billing not yet reconciled).
