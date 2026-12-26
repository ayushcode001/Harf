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

**Current milestone: M9.5 — Human-Verified Reading Quality, Pronunciation Reconstruction & Cross-Script Consistency (complete).**
Next milestone: **Reserved-page blind evaluation (`scan_04.png`), Demo, Video & Final Submission** (feature freeze: 29 December 2026).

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

Verified against live Indus API calls (cumulative M0–M9.5 estimated spend: **₹10.958463 ex-GST** out of 1,100 credits; `max_retries=0`, explicit timeouts, server-side `SecretStr` credentials only):

| Product | Endpoint / Model | Role in Harf | Verified Status |
| --- | --- | --- | --- |
| **Sarvam 105B** | `POST /v2/chat/completions`, `sarvam-105b` | Primary smoke test, `E2`/`E3` baselines, compact `r`/`b` & contrastive ablation comparisons (`reasoning_effort="none"` avoids thinking truncation) | Verified live; lower stability/boundary accuracy than Token Factory DeepSeek in M5/M6 dev suites |
| **Sarvam Token Factory** | `POST /v2/chat/completions`, `deepseekv4.1-flash-1017` | Default live `hybrid` compact selector, bounded L3 unknown-word fallback (quarantined in SQLite `l3_fallback_cache`), and contrastive local-window boundary selector | Verified live; **100% valid compact JSON** in M5 probes, **29/32** (`rot_0`) on M6 dev boundary suite, **90/110 (F1=0.882)** on M8 Izāfat suite |
| **Sarvam Prism** *(experimental)* | `POST /v2/systemone`, `sarvam-prism` | Experimental zero-shot Urdu boundary classifier (`hybrid_prism` opt-in mode only; **disabled** in default `hybrid` path) | Verified live; **32/32 order-invariant** on M6 suite, **21/32 (65.62%)** overall (**`0/6` `COMPOUND`**, 5 Izāfat FP on postpositions) |
| **Sarvam Document AI** *(opt-in)* | `POST /doc-ai/v1/job/parse`, `language="ur-IN"` | Single-page Nastaliq OCR in **Page** mode (`ALLOW_DOCUMENT_OCR=false` by default; ₹0.50/page ex-GST) | Verified live on 3 authorised scans; `2`-line couplet chunking reached **13/17 `hybrid_ok`**, `0` failed, `0` unresolved (`docs/m9_ocr_results.md`) |

> **Note**: Sarvam's standalone `/transliterate` endpoint does **not** support `ur-IN`. Contextual reasoning combined with deterministic rendering is therefore required.

## Development Results vs. Held-Out Evaluation

> [!IMPORTANT]
> **All scores reported below are exploratory development measurements** on permission-cleared development fixtures (`data/fixtures/dev_sher.json`, 16 original probes in `evaluation/experiments/dev_probes.json`, and 32 original boundary probes in `evaluation/experiments/m6_boundary_suite.json`).
>
> **Held-out human-verified benchmark count is currently `0` couplets.** A private 57-couplet reference pack remains strictly local, gitignored, never transmitted to external APIs, and unreviewed by a human annotator (`NEEDS_REVIEW: 43`, `UNREVIEWED: 14`). Do not interpret development scores as held-out generalization accuracy.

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

## Known Limitations

- **Zero human-verified held-out gold couplets** in HarfBench yet.
- **Homograph errors remain**: `P08` (`علم بلند ہوا`) returned `ilm` instead of `alam` ("banner").
- **L2 Romanisation inconsistencies**: upstream Wiktionary/Kaikki entries are not fully uniform against Harf's provisional standard (e.g., `خون` stores `xūn` instead of `ḳhūn`, while Devanagari `ख़ून` is correct).
- **Compound boundaries**: contrastive `deepseekv4.1-flash-1017` missed `3/6` compounds without curated lexicon hints (`B11`, `B13`, `B16`); `sarvam-prism` scored `0/6`.
- **Remaining OOV tokens**: `211` private tokens (`180` unique) remain unknown in the `13,811`-reading store.
- **Prosody is optional P2 only**: `backend/app/linguistics/prosody.py` requires an explicitly supplied target Bahr and syllable weights; automatic Taqti is not implemented.
- **M7 Literary Reading UI**: Built with React 19 + Tailwind CSS v4 (warm ivory/burgundy light mode, graphite/emerald dark mode, Stacked & Line-by-Line Interlinear views, script visibility filter, backend-driven connector-only linguistic annotations, offline/AI Hybrid mode switch with explicit 503 fallback). See [M7 Design System](docs/m7_design_system.md).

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
│   └── lexicon/           # Curated L1 seed lexicon (82 entries + 8 compound pairs)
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

Set `ALLOW_LIVE_INFERENCE=true` in `.env` (with `SARVAM_API_KEY`) to enable `mode: "hybrid"` or experimental `mode: "hybrid_prism"`.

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
- **Research & Results**: [M1 Research Suite](docs/research/README.md) · [M4 Baseline Results](docs/m4_baseline_results.md) · [M5 Hybrid Results](docs/m5_hybrid_results.md) · [M6 Boundary Results](docs/m6_boundary_results.md) · [M6 Error Analysis](docs/m6_error_analysis.md) · [M6 Prosody Feasibility](docs/m6_prosody_feasibility.md) · [M7 Design System](docs/m7_design_system.md)
- **Evaluation & Ops**: [HarfBench Spec](docs/harfbench_specification.md) · [Annotation Guidelines](docs/annotation_guidelines.md) · [Metrics Reference](docs/metrics_reference.md) · [Error Taxonomy](docs/error_taxonomy.md) · [Lexicon Integration](docs/lexicon_integration.md) · [API Budget](docs/budget.md) · [Decision Log](docs/decision_log.md) · [Roadmap](docs/roadmap.md) · [Hackathon Checklist](docs/hackathon_checklist.md)
