# PROJECT_STATE.md

*Compact session recovery tracker. Update at the end of every milestone.*

- **Current milestone**: M0 — Project Initialisation, Environment Setup, Repository Architecture, Agent Configuration and API Validation (**complete; local commit created**)
- **Last updated**: 2026-12-25 (IST)
- **Next recommended milestone**: M1 — Prior Art & Linguistic Resources

## Completed (M0)
- Workspace & tool audit (OS, `uv`, Python 3.12.16, Node v26.15.0, npm 11.21.3, Git 2.56.1).
- Git initialised on `main`, repo-local identity configured (`Ayush Patel`), remote `origin` set to `https://github.com/ayushcode001/Harf.git` (not pushed).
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
- **Not pushed yet**: Push to GitHub awaits explicit user permission.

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
- Estimated spend so far (M0, 3 smoke calls): **₹0.015407 ex-GST** (under ₹2.00 M0 ceiling; actual Indus billing not yet reconciled).
