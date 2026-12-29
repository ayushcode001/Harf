# Architecture

*Status: M9.6.3–M12 release candidate (shared couplet-preserving `poetry_orchestrator.py` across Text & Page APIs, end-to-end `enable_morph_candidates` & `dedupe_canonical_roman` flag propagation, cross-line `l3_decision_cache` isolation, `use_cache=False` zero-read/zero-write eval guard, single-page Nastaliq OCR + advisory OCR review diagnostics, source-aware idempotent Roman canonicaliser incl. `U+0360`, fixed `ئی` single-vowel & native `-nā/-nī/-ne` Devanagari rendering, `Tier C` lexical quarantine in isolated replacement DB, and React 19 literary **Page** & **Text** modes). Reserved-page blind check (`scan_04.png`) remains unexecuted.*

## High-Level Linguistic Pipeline

```text
Raw Urdu input
    ↓
Lossless Unicode normalisation and source alignment
    ↓
Tokenisation and verse segmentation
    ↓
Lexical pronunciation candidates
    ↓
Contextual model inference (Sarvam 105B / Token Factory / Prism experiments)
    ↓
Vowel and boundary disambiguation
    ↓
Structured linguistic validation
    ↓
Shared pronunciation representation (single source of truth)
    ↓
Devanagari renderer  +  Roman Urdu renderer (deterministic)
    ↓
Output validation and ambiguity reporting
```

## Shared Pronunciation Representation (Planned for M2/M5)

Each token / segment in the intermediate representation should carry:

- Original surface form (unmodified)
- Source offsets into raw input
- Line identifier (`misra_id`) and token identifier
- Candidate pronunciations
- Selected pronunciation
- Vowel information (short/long)
- Nasalisation (`Noon Ghunna`)
- Boundary type (`space`, `compound_hyphen`, `izafat`, `waw_e_atf`, `unresolved`)
- Explicit source evidence (lexicon, diacritic, model rationale)
- Uncertainty status & review status

Keeping raw input separate from normalised lookup forms preserves combining marks, diacritics, and exact source alignment. Rendering both output scripts deterministically from one representation guarantees cross-script consistency.

## Sarvam AI Integration Plan

Verified against `docs.sarvam.ai` on 2026-12-25:

| Product | Endpoint / Model | Role in Harf | Verified Status |
| --- | --- | --- | --- |
| **Sarvam 105B** | `POST /v2/chat/completions`, `sarvam-105b` | Contextual linguistic reasoning, vowel/Izāfat disambiguation, candidate selection | Docs confirm Urdu support; live test pending API key |
| **Token Factory** | `POST /v2/chat/completions`, `GET /v2/models` (e.g., `glm5.3-flash`, `deepseekv4.1-flash-1017`, `qwen38-27b`) | Independent secondary model comparison & disagreement analysis | Docs confirm endpoint & models; account enablement pending |
| **Sarvam Prism** | `POST /v2/systemone`, `sarvam-prism` | Candidate classification & boundary decisions (`noul`, `choice`, `score`) | Docs list English, 10 Indian languages, Hinglish; **Urdu tested in M4–M6 (experimental)** |
| **Sarvam Document AI** | `POST /doc-ai/v1/job/parse`, `language="ur-IN"` | Single-page Nastaliq OCR (`ALLOW_DOCUMENT_OCR` default `false`, ₹0.50/page ex-GST) | Verified live on authorised scans (`scan_03`/`01`/`02`); see `docs/m9_page_pipeline.md` |

> Note: Sarvam's standalone `/transliterate` endpoint does **not** support `ur-IN`. Context-aware reasoning via `/v2/chat/completions` + deterministic rendering is therefore essential.

## Frontend Architecture & Visual Direction (Planned for M7)

- **Stack**: React 19, TypeScript (`strict: true`), Vite, Tailwind CSS v4, shadcn/ui utilities/components where genuinely useful, Lucide React, native `fetch`, React Hooks, ESLint, Vitest, and React Testing Library.
- **Boundaries**: Functional React components only; no Redux, Next.js, or SSR. All linguistic processing and Sarvam API credentials stay exclusively on the Python backend.
- **Layout convention** (directories added only when populated):
  `src/{components/{ui,transliteration},features/transliteration,hooks,services,types,lib,styles,App.tsx,main.tsx}`.
- **Literary reading identity** — *Paste Urdu → Transliterate → Read both scripts*:
  - Warm ivory background (`#f8f5ef`), charcoal ink (`#221f1c`), restrained burgundy accent (`#6b2434`), generous whitespace.
  - Typography: `Noto Nastaliq Urdu` (RTL, preserving logical order & line boundaries), `Noto Serif Devanagari`, `EB Garamond`.
  - Avoid generic AI gradients, dashboards, chatbots, excessive cards, or heavy animations.

## Security & Usage Accounting

- Server-side `SARVAM_API_KEY` only (never in Vite/browser code or responses).
- Explicit timeouts and `max_retries=0` on provider calls.
- User poetry treated strictly as untrusted data (no instruction override).
- Planned local SQLite accounting table (`local_cache/harf_usage.sqlite3`) recording `provider`, `model_id`, `input_tokens`, `output_tokens`, `estimated_cost_inr`, `timestamp`, `experiment_id`, `success`, `latency_ms` — **without** logging private input text by default.
