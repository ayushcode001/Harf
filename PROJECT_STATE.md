# PROJECT_STATE.md

*Compact session recovery tracker. Update at the end of every milestone.*

- **Current milestone**: M5 — Hybrid Linguistic Transliteration Engine, Lexicon Expansion & Constrained Candidate Selection (**complete; local commit created**)
- **Last updated**: 2026-12-25 (IST)
- **Next recommended milestone**: M6 — Evaluation & Boundary Refinement (POS/etymology-enriched implicit Izāfat + human-reviewed HarfBench eval)

## Completed (M5)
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
- Estimated spend so far: **₹1.132630 ex-GST** (M0: ₹0.015407; M1–M3: ₹0.00; M4: ₹0.712871; **M5: ₹0.404352**; actual Indus billing not yet reconciled).
