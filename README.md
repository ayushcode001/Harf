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

**Current milestone: M5 — Hybrid Linguistic Transliteration Engine, Lexicon Expansion & Constrained Candidate Selection (complete).**
Next milestone: **M6 — Evaluation & Boundary Refinement** (and **M7 — Literary Reading UI**).

## Repository Layout

```text
Harf/
├── .agents/skills/        # Project-local Antigravity agent skills
├── .github/workflows/     # Offline CI (Ruff, pytest, ESLint, Vitest, React build)
├── backend/
│   ├── app/               # FastAPI app, config, health route, Sarvam wrapper
│   └── tests/             # Offline unit tests + opt-in live test
├── frontend/              # Minimal React + TypeScript + Vite + Tailwind shell
├── data/
│   ├── fixtures/          # UTF-8 development reference sher (never held-out!)
│   ├── lexicon/           # Future dictionary notes (M1/M2)
│   └── references/        # Linguistic reference tracking
├── evaluation/            # Future benchmark datasets & reports (M3+)
├── docs/                  # Problem statement, architecture, specs, plans
├── scripts/               # Standalone Sarvam smoke test
├── AGENTS.md              # Persistent agent operating instructions
├── PROJECT_STATE.md       # Compact milestone & session state tracker
└── pyproject.toml         # Python dependencies & tool config (locked via uv.lock)
```

## Quick Start (Local Development)

### Backend

```powershell
# 1. Install locked Python 3.12 dependencies into .venv
uv sync --python 3.12

# 2. Configure local secrets (optional for offline tests)
Copy-Item .env.example .env
# Edit .env locally and set SARVAM_API_KEY (never commit .env)

# 3. Run offline lint, format check, and tests
.venv\Scripts\ruff.exe check backend scripts
.venv\Scripts\ruff.exe format --check backend scripts
.venv\Scripts\pytest.exe -v

# 4. Run the development server
.venv\Scripts\uvicorn.exe app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

### Frontend

```powershell
npm --prefix frontend install
npm --prefix frontend run dev
# Lint, tests, typecheck + production build
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
```

### Optional Live Sarvam Smoke Test (M0)

```powershell
.venv\Scripts\python.exe scripts/smoke_test_sarvam.py
```

Requires `SARVAM_API_KEY` in your local `.env` or shell environment. Sends a single bounded request for `جنبش لب` to `sarvam-105b` (ceiling ₹2; typical cost < ₹0.02).

## Documentation

- [Problem Statement](docs/problem_statement.md)
- [Architecture](docs/architecture.md)
- [Linguistic Specification](docs/linguistic_specification.md)
- [Research Plan](docs/research_plan.md)
- [Evaluation Protocol](docs/evaluation_protocol.md)
- [Roadmap](docs/roadmap.md)
- [Hackathon Checklist](docs/hackathon_checklist.md)
- [API Budget](docs/budget.md)
- [Decision Log](docs/decision_log.md)
- [M1 Research Suite](docs/research/README.md) ([Executive Summary](docs/research/10_m1_executive_summary.md))
### Baseline Transliteration CLI (M4)

```powershell
.venv\Scripts\python.exe -X utf8 -m evaluation.run_baseline --method e0 --fixture data/fixtures/dev_sher.json
.venv\Scripts\python.exe -X utf8 -m evaluation.run_baseline --method e1 --fixture data/fixtures/dev_sher.json
.venv\Scripts\python.exe -X utf8 -m evaluation.run_baseline --method compare --fixture data/fixtures/dev_sher.json --offline
```

- [Harf Transliteration Standard v1.0 (Provisional)](docs/harf_transliteration_standard.md)
### Transliteration API (`POST /api/transliterate`, M5)

```powershell
# Start local backend (offline mode requires no API key; set ALLOW_LIVE_INFERENCE=true in .env for live hybrid)
.venv\Scripts\uvicorn.exe app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000

# Call endpoint from PowerShell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/transliterate" `
  -ContentType "application/json; charset=utf-8" `
  -Body '{"text":"خوں شدن","mode":"offline"}'
```

- [M5 Hybrid Results](docs/m5_hybrid_results.md) | [M5 Error Analysis](docs/m5_error_analysis.md) | [M4 Baseline Results](docs/m4_baseline_results.md) | [Lexicon Integration](docs/lexicon_integration.md)
- [HarfBench Specification](docs/harfbench_specification.md) | [Annotation Guidelines](docs/annotation_guidelines.md) | [Metrics Reference](docs/metrics_reference.md) | [Error Taxonomy](docs/error_taxonomy.md)
