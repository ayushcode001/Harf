# Harf — حرف | हर्फ़

**One language. Three scripts.**

> A significant barrier to reading Urdu literature is the unfamiliarity of many readers with the Nastaliq script, despite their understanding of spoken Urdu. Conventional character-level transliteration often fails to recover implicit vowels, Izāfat, nasalisation and classical poetic pronunciations, compromising the original reading experience.
>
> Harf addresses this through a context-aware transliteration engine that converts Urdu poetry into Devanagari and Roman Urdu while preserving its phonetic, linguistic and poetic integrity. It enables readers to independently explore classical Urdu literature in scripts they already understand.

---

## Project Identity

| Field | Value |
| --- | --- |
| Project | Harf (`حرف` / `हर्फ़`) |
| Author | Aayushmaan Patel — IIT Madras (Data Science and Applications) |
| Event | Sarvam AI Year-End Hackathon 2026 |
| Track | Resolution 01 — Read More Books |
| Build window | 25–30 December 2026 (feature freeze: 29 December 2026) |

## Status

**Current milestone: M10 — Model-First `A3` Production Integration & Low-Latency Reading Experience (complete offline; `legacy_hybrid` retained as committed default rollback).**
Includes **M9.6.3** (shared couplet-preserving Text/Page orchestration, `enable_morph_candidates` & `dedupe_canonical_roman` flag propagation, cross-line `l3_decision_cache` isolation), **Model-First comparison (`6d31070`)** (`A3` beat `A0` and `A5` on 14 public-safe synthetic cases at `-61.9%` cost), and **M10** (`model_first_a3` configurable strategy, thread-safe context-aware LRU+TTL+singleflight cache, bounded concurrent `B0`–`B5` batching, progressive in-order SSE streaming via `POST /api/transliterate/stream`, honest `annotations_available=False` reading status, and Text/Page parity). Reserved blind page evaluation (`scan_04.png`) has **not** been executed. See [`docs/m10_a3_production_report.md`](docs/m10_a3_production_report.md) and [`docs/release_readiness.md`](docs/release_readiness.md).

## Architecture Overview

Harf separates linguistic reasoning from target-script rendering via a shared source-aligned intermediate representation (`SherIR` / `MisraIR`):

```text
Immutable Urdu input (NFC preserved, exact code-point spans)
    ↓
Tokenisation & three-level lexical lookup (L1 curated seed → L2 Tier A/B SQLite → morphology hints)
    ↓
MWE phrase evidence + explicit diacritic / postposition grammar guards
    ↓
Constrained Sarvam contextual selection (compact r/b + contrastive local-window A/B/C + isolated L3 OOV cache)
    ↓
Independent fallback preservation (malformed boundary arrays or timeouts NEVER degrade known words to E0)
    ↓
Deterministic dual-script renderers (Devanagari + Roman Urdu) + cross-script structural validator
```

## Sarvam AI Integrations

Verified against live Indus API calls (cumulative M0–Model-First estimated spend: **₹13.279878 ex-GST** out of 1,100 credits; `max_retries=0`, explicit timeouts, server-side `SecretStr` credentials only):

| Product | Endpoint / Model | Role in Harf | Verified Status |
| --- | --- | --- | --- |
| **Sarvam Token Factory** | `POST /v2/chat/completions`, `deepseekv4.1-flash-1017` | Default live `AI Hybrid` source-addressed selector (`r` + `b`), bounded L3 OOV fallback (quarantined in SQLite `l3_fallback_cache`), and contrastive local-window boundary selector | Verified live; **15/16 `hybrid_ok`**, **0/0** malformed `r`/`b` warnings, **3/3** repeat consistency (`docs/m9_6_reliability_results.md`) |
| **Sarvam Document AI** *(opt-in)* | `POST /doc-ai/v1/job/parse`, `language="ur-IN"` | Single-page Nastaliq OCR in **Page Mode** (`ALLOW_DOCUMENT_OCR=false` by default; ₹0.50/page ex-GST) | Verified live on 3 authorised scans: `CER_strict = 0.0026`, `WER_strict = 0.0108`, **31/33** exact lines vs owner-reviewed Urdu (`docs/m9_5_quality_baseline.md`) |
| **Sarvam 105B** *(experimental)* | `POST /v2/chat/completions`, `sarvam-105b` | Primary M0 smoke test, `E2`/`E3` baselines, and M5/M6/M8 comparative ablations (`reasoning_effort="none"`) | Verified live; lower boundary accuracy/stability than Token Factory DeepSeek in dev suites |
| **Sarvam Prism** *(experimental)* | `POST /v2/systemone`, `sarvam-prism` | Experimental zero-shot Urdu boundary classifier (`hybrid_prism` opt-in mode only; **disabled** in default `hybrid` path) | Verified live; **32/32 order-invariant** on M6 suite, **21/32 (65.62%)** overall (**`0/6` `COMPOUND`**, 5 Izāfat FP on postpositions) |

> **Note**: Sarvam's standalone `/transliterate` endpoint does **not** support `ur-IN`. Contextual reasoning combined with deterministic rendering is therefore required.

## Development Results vs. Held-Out Evaluation

> [!IMPORTANT]
> **All scores reported below are exploratory development measurements** on permission-cleared development fixtures (`data/fixtures/dev_sher.json`, 16 original probes in `evaluation/experiments/dev_probes.json`, and 32 original boundary probes in `evaluation/experiments/m6_boundary_suite.json`).
>
> **Held-out human-verified benchmark count is currently `0` couplets.** A private 57-couplet reference pack remains strictly local, gitignored, never transmitted to external APIs, and unreviewed by a human annotator (`NEEDS_REVIEW: 43`, `UNREVIEWED: 14`). Do not interpret development scores as held-out generalization accuracy.

### Model-First `A3` vs Frozen `A0` *(Exploratory Synthetic Dev Suite — NOT Held-Out)*

Measured live on `deepseekv4.1-flash-1017` over `14` independently authored public-safe synthetic cases (`evaluation/experiments/model_first_regression_suite.json`; **`₹1.442017` ex-GST** total incl. initial `A0` run; full breakdown in [`docs/model_first_live_results.md`](docs/model_first_live_results.md)):

| Metric | `A0` *(Frozen Hybrid)* | **`A3`** *(Expert Prompt + Ghazal Context)* | `A5` *(Open-Vocab Split Spans)* |
| --- | ---: | ---: | ---: |
| Exact both (`D & R`) | `0 / 14` (0.0%) | **`7 / 14` (50.0%)** | `3 / 14` (21.4%) |
| Devanagari / Roman words | `80/120` / `80/120` | **`115/120` (95.8%) / `111/120` (92.5%)** | `66/120` / `64/120` |
| Homograph key hits | `6 / 8` | **`8 / 8`** | `7 / 8` |
| API calls / est. cost | `67` / `₹0.3940` | **`14` / `₹0.1502` (-61.9%)** | `16` / `₹0.4508` |

*Note: Offline `B0`–`B5` latency figures in [`docs/m10_a3_production_report.md`](docs/m10_a3_production_report.md) are **simulated** (not live provider timings). Live `B5` latency benchmarking has not been run yet. Never extrapolate universal 100% accuracy from 14 synthetic cases.*

## M10 Architecture Highlights

- **Model-first contextual strategy (`model_first_a3`)**: Sends full `ghazal_context` + current batch `target_lines`, validates structure deterministically (zero naive word-count equality), retries failing batches once selectively, and returns truthful `annotations_available=False` (never fabricates token spans).
- **Context-aware caching (`backend/app/engine/a3_cache.py`)**: Thread-safe LRU+TTL cache with **singleflight** coalescing keyed on SHA-256 of source lines, surrounding context, line boundaries, model, prompt, convention, params, and pipeline version. Never caches partial/malformed/error responses; `bypass_cache=True` skips reads & writes.
- **Bounded parallel processing (`backend/app/engine/a3_production.py`)**: Supports `B0`–`B5` (default `B5`: `a3_batch_shers=2`, `a3_max_concurrency=2` semaphore via `asyncio.to_thread`) with singleton `SarvamClient` HTTP connection reuse.
- **Progressive SSE rendering (`POST /api/transliterate/stream`)**: Emits ordered, validated shers progressively while later batches finish (`progress`, `sher`, `complete`, `error`), with abort/cancellation and stale-request protection in React (`useTransliteration.ts`).

### Key M6 Development Observations (`₹0.669678` ex-GST)

- **Fallback preservation (`M6.1`)**: `R1_sarvam105b` returned `invalid_r_length:16!=17` and `invalid_b_length:16!=15`, yet preserved all 17 L1/L2 lexical words with `0` degraded to `E0` (fixing the M5 regression).
- **`dev_sher.json` ablation progression** *(authoritative dev reference — never held-out, zero hardcoding)*:
  - `R0` (frozen M5 `H4`): missed both implicit Izāfats (`…ḳhūñ-shudan dil…`, `…jumbish lab…`).
  - `R3_grammar` / `R4_mwe`: recovered `shudan-e-dil` but over-inserted false Izāfat (`kyā-e-vaj.h` / `tum-e-jumbish-lab`).
  - **`R5_contrastive_ds` (`deepseekv4.1-flash-1017`)**: exact development-fixture match — `क्या वजह कहें ख़ूँ-शुदन-ए-दिल की पियारे / देखो तो हो आईने में तुम जुम्बिश-ए-लब को` (`kyā vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre / dekho to ho ā.īne meñ tum jumbish-e-lab ko`, ₹0.057782, 0 warnings, 0 script leakage).
- **32-case original boundary suite (`m6_boundary_suite.json`, dev-only)**:
  - `deepseekv4.1-flash-1017` contrastive: **`29/32 (90.62%)`** `rot_0` / **`28/32 (87.50%)`** `rot_1` (`rot_agree=30/32`, `IZAFAT 13/13`, `SPACE 9/9`, `COMPOUND 3/6`, `ATF 4/4`).
  - `sarvam-105b` contrastive: `16/32 (50.00%)` `rot_0` / `21/32 (65.62%)` `rot_1` (`rot_agree=24/32`).
  - `sarvam-prism` *(experimental)*: `21/32 (65.62%)` `fwd` & `rev` (`order_agree=32/32`, `IZAFAT 11/13` with 5 FP, `COMPOUND 0/6`, `SPACE 6/9`, `ATF 4/4`).
- **16 original dev probes (`R4`)**: `16/16 complete`, `0 unresolved`, `0 script leakage` (₹0.130448).
- **Local SQLite lexical coverage** *(private `Harf_Reference` measured locally in aggregate only — zero verses exposed)*: token coverage **`33.85%` (M4) → `71.52%` (M5) → `78.22%` (M6)** (`758/969`); unique **`10.88%` → `55.86%` → `62.34%`** (`298/478`); plus `39` lemma-backed morphology-reachable tokens (`82.25%` combined reach).

- **Known release note**: Local `local_cache/lexicon.sqlite3` (`13,824` rows) stays intact for rollback; the M9.6.2 replacement DB (`local_cache/lexicon_m9_6_2.sqlite3`, `13,871` rows, `67` quarantined `Tier C`, `0` legacy cache rows) can be activated reversibly via `LEXICON_DB_PATH=local_cache/lexicon_m9_6_2.sqlite3` in local `.env`.

### M9.6 Human-Reviewed Development Results *(Development Data — NOT Held-Out)*

Measured on **32 owner-approved poetic lines (`16` couplets)** + `1` dedication from 3 authorised scanned development pages (`gold_v1.jsonl`, gitignored; **not** a blind benchmark; `scan_04.png` remains reserved and untouched):

- **OCR (`Sarvam Document AI P0` vs owner-approved Urdu)**: `CER_strict = 0.0026`, `WER_strict = 0.0108`, **`31/33 (93.9%)`** exact lines, `33/33` reading order.
- **Source-aligned boundaries (`B1`, identical in both scripts, `32/32` rendering fidelity)**: Izāfat **`TP=12, FP=1, FN=0` (`P=0.9231, R=1.0000, F1=0.9600`)**; Atf **`5/5 (F1=1.0000)`**.
- **Editorial exactness (`B1` vs frozen M9 `R0`)**: Devanagari exact **`9/32 → 26/32 (81.3%)`**; Roman exact **`8/32 → 22/32 (68.8%)`**; Both **`3/32 → 19/32 (59.4%)`**; complete sher exact **`11/16` Deva, `7/16` Rom, `6/16` Both**; corrections / 100 ref words **`14.13 → 2.23` Deva / `14.50 → 3.72` Rom**; `CER_dev = 0.0077`, `CER_rom = 0.0128`.
- **Reliability**: **`15/16` `hybrid_ok`**, `0` `hybrid_failed`, **`0/0`** `invalid_r`/`invalid_b` warnings, **`3/3`** exact pass-2 repeatability on hard couplets.

## Known Limitations

- **Zero blind held-out benchmark score yet**: reserved page `scan_04.png` has not been evaluated, and the 57-couplet private HarfBench pack remains unreviewed.
- **Remaining M9.6 dev errors**: 1 Izāfat FP (`scan_01_L04`), 1 single-token fallback couplet (`scan_02_C03`), and minor editorial apostrophe/L3 spelling differences.
- **Rare OCR diacritics**: Document AI `P0` retains `ں` reliably but omits short-vowel marks (`zabar`/`zer`/`pesh`) and `takhallus` (`ؔ`) on low-res scans; human review in the Page Mode editor remains recommended.
- **Compound boundaries & homographs**: Contrastive `deepseekv4.1-flash-1017` missed `3/6` uncurated M6 compounds; `sarvam-prism` scored `0/6`.
- **Prosody is optional P2 only**: `backend/app/linguistics/prosody.py` requires an explicitly supplied target Bahr and syllable weights; automatic Taqti is not implemented.

## Application Modes (Text & Page)

- **Text Mode**: Paste Urdu poetry, choose **AI Hybrid** or **Offline**, read in **Stacked** or **Line-by-Line (Interlinear)** view, filter scripts (`All`/`Urdu`/`Devanagari`/`Roman`), adjust optical font scale, and inspect backend-driven connector-only highlights (`-e-`/`-ए-`, `-`, `-o-`/`-ओ-`).
- **Page Mode**: Upload one PNG/JPEG poetry page (client preview, zero auto-upload, explicit **Extract Urdu** with Sarvam external-processing disclosure), inspect/edit RTL Nastaliq alongside the scan (**Reset to Raw OCR**), transliterate in couplet-aware chunks (**AI Hybrid** or **Offline**), and export Copy / UTF-8 `.txt` / Print-friendly `.html`. No poetry is stored in `localStorage`.

## Repository Layout

```text
Harf/
├── .agents/skills/        # Project-local Antigravity agent skills
├── .github/workflows/     # Offline CI (Ruff, pytest, ESLint, Vitest, React build)
├── backend/
│   ├── app/
│   │   ├── api/           # Health + POST /api/transliterate (offline, hybrid, diagnostic)
│   │   ├── engine/        # Baselines (E0–E3b), compact/contrastive selectors, hybrid pipeline
│   │   ├── linguistics/   # Unicode utils, SQLite lexicon, morphology, MWE, prosody, renderers
│   │   ├── providers/     # Sarvam AI SDK wrapper (SecretStr, timeouts, max_retries=0)
│   │   └── schemas/       # Shared M2 SherIR/MisraIR & usage schemas
│   └── tests/             # Offline unit/regression tests + opt-in @pytest.mark.live test
├── frontend/              # Minimal React 19 + TypeScript + Vite + Tailwind v4 shell (UI in M7)
├── data/
│   ├── fixtures/          # UTF-8 development reference sher (never held-out!)
│   └── lexicon/           # Curated L1 seed lexicon (120 readings + 8 compound pairs)
├── evaluation/            # HarfBench v1.0 schemas, adapters, 4-layer metrics, CLI, dev probes
├── docs/                  # Specs, research suite, M4–M6 results, error analysis, budget, decisions
├── scripts/               # Sarvam smoke test, lexicon importer, M4–M6 experiment runners
├── AGENTS.md              # Persistent agent operating instructions
├── PROJECT_STATE.md       # Compact milestone & session state tracker
└── pyproject.toml         # Python dependencies & tool config (locked via uv.lock)
```

*Gitignored local-only paths (never committed): `.env`, `data/private/`, `data/raw/`, `local_cache/` (`lexicon.sqlite3`, experiment caches/ledgers), `.venv/`, `frontend/node_modules/`, `frontend/dist/`.*

## Quick Start (Local Development)

### Backend

```powershell
# 1. Install locked Python 3.12 dependencies into .venv
uv sync --python 3.12

# 2. Configure local secrets (optional for offline mode & all unit tests)
Copy-Item .env.example .env
# Edit .env locally and set SARVAM_API_KEY (never commit .env)

# 3. Run offline lint, format check, and tests
.venv\Scripts\ruff.exe check backend evaluation scripts
.venv\Scripts\ruff.exe format --check backend evaluation scripts
.venv\Scripts\pytest.exe -q

# 4. Start local API server (offline mode needs no API key)
.venv\Scripts\uvicorn.exe app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

### Optional Local Lexicon Expansion (`L2`, CC BY-SA 4.0)

Downloads `qmmughal/urdu-open-lexicon` (`3.42 MB` raw parquets) into gitignored `data/raw/` and populates `local_cache/lexicon.sqlite3` (`13,811` Tier A/B readings + `215` MWE phrases):

```powershell
uv run --with pyarrow python -X utf8 scripts/import_lexicon.py
```

Without this step, the API automatically falls back to the curated L1 seed lexicon in `data/lexicon/seed_urdu_lexicon.json`.

### Calling `POST /api/transliterate`

```powershell
# Offline mode (zero API calls, no key required)
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/transliterate" `
  -ContentType "application/json; charset=utf-8" `
  -Body '{"text":"خوں شدن","mode":"offline"}'

# Diagnostic mode (returns UI-safe token/boundary provenance & cross-script checks)
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/transliterate" `
  -ContentType "application/json; charset=utf-8" `
  -Body '{"text":"جنبش لب","mode":"diagnostic"}'
```

Set `ALLOW_LIVE_INFERENCE=true` in `.env` (with `SARVAM_API_KEY`) to enable `mode: "hybrid"` or experimental `mode: "hybrid_prism"`. Set `ALLOW_DOCUMENT_OCR=true` to enable **Sarvam Document AI** in Page Mode (defaults to `false`).

#### Activating `model_first_a3` & Instant Rollback

Committed default remains `HYBRID_STRATEGY=legacy_hybrid` (frozen `A0`). To enable `A3` locally without code changes, add to gitignored `.env` and restart `uvicorn`:

```text
HYBRID_STRATEGY=model_first_a3
A3_BATCH_STRATEGY=B5
A3_BATCH_SHERS=2
A3_MAX_CONCURRENCY=2
A3_CACHE_ENABLED=true
```

To roll back instantaneously to frozen `A0`, set `HYBRID_STRATEGY=legacy_hybrid` (or remove the line) and restart `uvicorn`. Zero database or frontend migrations are required.

Required environment variable names (keep values exclusively in local gitignored `.env`, never commit):
- `SARVAM_API_KEY` — Server-side Sarvam API key (optional for Offline mode & unit tests)
- `ALLOW_LIVE_INFERENCE` — Enables live `AI Hybrid` transliteration (`false` by default)
- `HYBRID_STRATEGY` — `legacy_hybrid` (default rollback) or `model_first_a3`
- `A3_BATCH_STRATEGY` — `B0`–`B5` batching strategy (default `B5`)
- `A3_BATCH_SHERS` / `A3_MAX_CONCURRENCY` — Couplets per batch (`2`) and semaphore cap (`2`)
- `A3_CACHE_ENABLED` — Enables context-aware LRU+TTL+singleflight cache (`true`)
- `ALLOW_DOCUMENT_OCR` — Enables live Sarvam Document AI Parse OCR in Page Mode (`false` by default)

### Baseline CLI (M4) & Frontend Shell

```powershell
# Baseline comparison (offline)
.venv\Scripts\python.exe -X utf8 -m evaluation.run_baseline --method compare --fixture data/fixtures/dev_sher.json --offline

# Frontend shell lint, test, typecheck + production build
npm --prefix frontend install
npm --prefix frontend run lint
npm --prefix frontend test -- --pool=forks --poolOptions.forks.singleFork=true
npm --prefix frontend run build
```

### Optional Live Sarvam Smoke Test (M0)

```powershell
.venv\Scripts\python.exe scripts/smoke_test_sarvam.py
```

Requires `SARVAM_API_KEY` in `.env` or shell environment. Sends one bounded request for `جنبش لب` to `sarvam-105b` (ceiling ₹2; typical cost < ₹0.02).

## Third-Party Lexical Resource Attribution & Licensing

- **`qmmughal/urdu-open-lexicon`** (pinned revision `e5aa30a90211fdb46e4ed7145e5a12215b1eedb2`, licence: **CC BY-SA 4.0**), derived from:
  - English Wiktionary via **Kaikki.org** / `wiktextract` (Tatu Ylonen, LREC 2022)
  - Urdu Wiktionary (`urwiktionary`)
- Raw downloaded parquets and the derived SQLite store stay strictly in gitignored local paths (`data/raw/`, `local_cache/`) and are **not** redistributed in this repository.
- **No GPL-3.0 code vendored**: `aruuz-nigar` is **not** copied or imported; `backend/app/linguistics/prosody.py` is a clean-room DP compatibility matcher.
- See [Lexicon Integration](docs/lexicon_integration.md) and [M1 Resource Inventory](docs/research/02_resource_inventory.md) for full provenance details.

## Documentation

- **Core Specs**: [Problem Statement](docs/problem_statement.md) · [Architecture](docs/architecture.md) · [Linguistic Specification](docs/linguistic_specification.md) · [Harf Transliteration Standard v1.0 (Provisional)](docs/harf_transliteration_standard.md)
- **Research & Results**: [M1 Research Suite](docs/research/README.md) · [M4 Baseline Results](docs/m4_baseline_results.md) · [M5 Hybrid Results](docs/m5_hybrid_results.md) · [M6 Boundary Results](docs/m6_boundary_results.md) · [M6 Error Analysis](docs/m6_error_analysis.md) · [M7 Design System](docs/m7_design_system.md) · [M8 Izāfat Results](docs/m8_izafat_results.md) · [M9 OCR Results](docs/m9_ocr_results.md) · [M9.5 Quality Baseline](docs/m9_5_quality_baseline.md) · [M9.5 Results](docs/m9_5_results.md) · [M9.6 Reliability Results](docs/m9_6_reliability_results.md) · [Reserved-Page Protocol](docs/reserved_page_protocol.md) · [M9.6-D1 Corpus Audit](docs/rekhta_corpus_audit.md) · [M9.6-D1 Alignment Feasibility](docs/rekhta_alignment_feasibility.md) · [M9.6-D1 Memory Feasibility](docs/linguistic_memory_feasibility.md) · [M9.6-D2 Memory Integration](docs/m9_6_d2_memory_integration.md) · [M9.6-D2 Retrieval Experiments](docs/m9_6_d2_retrieval_experiments.md) · [M9.6-D3 Lexicon Integrity](docs/m9_6_d3_lexicon_integrity.md) · [M9.6-D3 Lexical Experiments](docs/m9_6_d3_lexical_experiments.md) · [M9.6-D3 Memory Refinement](docs/m9_6_d3_memory_refinement.md) · [M9.6-D3 Cache Audit](docs/m9_6_d3_cache_audit.md) · [M9.6.2 Production Repairs](docs/m9_6_2_production_repairs.md) · [M9.6.2 Cache Design](docs/m9_6_2_cache_design.md) · [M9.6.2 Before/After](docs/m9_6_2_before_after.md) · [M9.6.2 Error Analysis](docs/m9_6_2_error_analysis.md)
- **Evaluation & Ops**: [HarfBench Spec](docs/harfbench_specification.md) · [Annotation Guidelines](docs/annotation_guidelines.md) · [Metrics Reference](docs/metrics_reference.md) · [Error Taxonomy](docs/error_taxonomy.md) · [Lexicon Integration](docs/lexicon_integration.md) · [API Budget](docs/budget.md) · [Decision Log](docs/decision_log.md) · [Roadmap](docs/roadmap.md) · [Hackathon Checklist](docs/hackathon_checklist.md)
