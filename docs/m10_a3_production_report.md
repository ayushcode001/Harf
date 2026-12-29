# Harf — M10 Model-First `A3` Production Integration & Low-Latency Report

**Date**: 29 December 2026 (IST)  
**Baseline**: `6d31070` (live decisive comparison `A0` vs `A3` vs `A5`)  
**API spend during M10 implementation**: **₹0.00** (offline mocked & simulated verification only; zero private data / `scan_04.png` access; zero lexical expansion).

---

## 1. Honest Audit of `A3`'s `95.8%` Word vs `50.0%` Exact-Case Gap

Direct inspection of all `7 / 14` non-exact cases in `local_cache/model_first_eval_v1.json` (`lenD == lenR == expected`, zero omissions, zero insertions, zero Izāfat/Atf/homograph/morphology errors):

| Case | Diff (`Expected` → `A3`) | Honest Linguistic Classification |
| --- | --- | --- |
| `SYN-HOM-01` | `जब़ीं` → `जबीं` | **Reference typo** (native/Urdu `ب` does not take nuqta; `A3` is right) |
| `SYN-HOM-03` | `ṭhaṇḍī` → `ṭhanḍī` | Genuine subtle Roman retroflex nasal omission (`n` vs `ṇ` before `ḍ`) |
| `SYN-OCR-02` | `rañg` → `rang` | Genuine subtle Roman nasalisation omission (`ñ` missing before `g`) |
| `SYN-MORPH-02` | `va.da` → `vāda`, `वह`/`voh` → `वो`/`vo`, `ā.eñge` → `āeñge` | 1 vowel-length note (`وعدہ` has short `a` + ain, not long `ā`), 2 editorial variants |
| `SYN-HOM-05` | `सुब्ह`/`sub.h` → `सुबह`/`subah`, `ga.e` → `gae` | Classical poetic cluster vs colloquial + editorial dot hiatus |
| `SYN-OCR-03` | `सफ़्हा`/`saf.ha` → `सफ़हा`/`safha` | Classical cluster vs colloquial variant |
| `SYN-GRAM-01` | `मुत्मइन`/`mutma.in` → `मुतमइन`/`mutma'in` | Dot hiatus vs apostrophe + schwa convention |

*(No dictionary entries or hardcoded phrase fixes were added. Instead, `A3_PROD_SYSTEM_PROMPT_V2` clarifies general Devanagari nuqta rules, retroflex `ṇ`, nasal `ñ`, and classical consistency while preserving immutable `A3_GHAZAL_SHER_SYSTEM_PROMPT` untouched as `B0`.)*

---

## 2. Production Architecture & Instant Rollback

- **Configurable strategy** (`backend/app/config.py`): `hybrid_strategy: Literal["legacy_hybrid", "model_first_a3"] = "legacy_hybrid"` (safe default rollback in committed config; flip locally via `HYBRID_STRATEGY=model_first_a3` in `.env` — zero code edits!).
- **Additional settings**: `a3_batch_strategy` (`B0`–`B5`, default `B5`), `a3_batch_shers=2`, `a3_max_concurrency=2`, `a3_cache_enabled=True`, `a3_cache_max_entries=256`, `a3_cache_ttl_seconds=86400`.
- **Context-aware thread-safe cache** (`backend/app/engine/a3_cache.py`):
  - Full SHA-256 key over `target_lines`, `ghazal_context`, `line_boundaries`, `model_id`, `prompt_version`, `convention_version`, `temperature`, `reasoning_effort`, `max_tokens`, `pipeline_version`.
  - Zero word-only caching; zero cross-context contamination; **never** caches partial, malformed, or transient error results; bounded LRU + TTL; **singleflight** coalescing (`1` provider call for concurrent identical requests); `bypass_cache=True` / `use_cache=False` performs zero reads & zero writes.
- **Shared A3 engine** (`backend/app/engine/a3_production.py`):
  - Non-blocking `asyncio.Semaphore` + `asyncio.to_thread` execution; singleton `SarvamClient` HTTP connection reuse in `api/transliterate.py`.
  - Monotonic stage telemetry (`parse_ms`, `preprocess_ms`, `provider_ms`, `json_parse_ms`, `validate_ms`, `repair_ms`, `render_ms`, `ttfb_sher_ms`, `total_ms`).
  - Strict deterministic validation (line count, ordering, script contamination, duplicate Izāfat/Atf, orphan hyphens, empty readings, unexpected prose, truncation — **zero naive word-count equality** so `1:many`/`many:1` OCR segmentation works).
  - Selective single-attempt repair (`max_repairs=1`, never retries auth/429); honest `partial`/`failed` status; truthful `annotations_available=False` (never fabricates token spans!).
- **Endpoints**:
  - `GET /api/health` exposes safe `hybrid_strategy`.
  - `POST /api/transliterate` & `POST /api/page/transliterate` share the exact same `run_a3_document` pathway when `hybrid_strategy="model_first_a3"`.
  - New **`POST /api/transliterate/stream`** emits ordered SSE events (`progress`, `sher`, `complete`, `error`) — buffering out-of-order concurrent batches cleanly so poem order is always preserved.
- **Progressive Frontend UX**:
  - `streamTransliterate(...)` native `fetch` SSE reader (`services/api.ts`), abort/cancellation + stale-request guard (`useTransliteration.ts`), truthful progress & progressive sher preview (`LoadingState.tsx`), and honest `"line-level contextual reading"` footer when `annotations_available === false` (`ReadingView.tsx`). Preserves Recommended Blend visual identity and zero raw model IDs.

---

## 3. Offline Simulated `B0`–`B5` Latency Breakdown *(NOT Live Provider Timings)*

Measured via `scratch/bench_b0_b5_sim.py` (`base=80ms + 25ms/line` simulated provider):

| Strategy | 5 shers total | 5 shers `ttfb_sher` | 10 shers total | 10 shers `ttfb_sher` | Calls (5 / 10) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `B0` (whole ghazal, v1 prompt) | `343.1 ms` | `342.9 ms` | `581.4 ms` | `581.3 ms` | `1 / 1` |
| `B1` (1 sher/req, seq) | `656.1 ms` | **`131.9 ms`** | `1,312.3 ms` | **`131.5 ms`** | `5 / 10` |
| `B2` (2 shers/req, seq) | `493.1 ms` | `181.2 ms` | `905.7 ms` | `181.2 ms` | `3 / 5` |
| `B3` (3 shers/req, seq) | `412.3 ms` | `231.2 ms` | `826.3 ms` | `231.3 ms` | `2 / 4` |
| `B4` (whole ghazal, v2 prompt) | `331.5 ms` | `331.4 ms` | `581.8 ms` | `581.7 ms` | `1 / 1` |
| **`B5` (2 shers/req, conc=2)** | **`314.1 ms`** | **`182.4 ms`** | **`544.4 ms`** | **`181.3 ms`** | `3 / 5` |

*Key takeaway*: JSON parse + validation + rendering takes `< 0.5 ms` total. **`B5`** delivers the best combination of total latency and fast time-to-first-visible-sher (`ttfb_sher`).

---

## 4. Acceptance Targets vs Measured Status

| Target | Status |
| --- | --- |
| Cached transliteration `< 100 ms` | **Met offline** (warm A3 cache test passed `< 100 ms` in `test_m10_a3_production.py`) |
| Single sher `< 2 s` | Pending live `B5` check *(prior `A3` avg on 14 cases: `1.24 s`)* |
| First visible sher `< 2.5 s` | Pending live SSE check |
| 5 shers `< 5 s` / 10 shers `< 8 s` | Pending live `B5` benchmark |
| Scanned page incl. OCR `< 12 s` | Pending live benchmark *(prior Doc AI OCR: `~2.65 s`)* |

---

## 5. Projected Live Benchmark Plan (NOT Executed — `₹0.00` Spent Here)

Using `deepseekv4.1-flash-1017` (`₹14/₹55` per 1M tokens ex-GST):
- **Single sher + 5-sher + 10-sher ghazal × `B0` vs `B4` vs `B5`** (cold + warm cache): **`~₹0.35–₹0.60` ex-GST** total.
- **Exact PowerShell startup with `model_first_a3` enabled locally** (in gitignored `.env`, never commit):
  ```powershell
  # Set in local .env:
  # ALLOW_LIVE_INFERENCE=true
  # HYBRID_STRATEGY=model_first_a3
  # A3_BATCH_STRATEGY=B5
  .venv\Scripts\uvicorn.exe app.main:app --app-dir backend --host 127.0.0.1 --port 8000
  npm --prefix frontend run dev
  ```
- **Instant rollback to frozen `A0`**: set `HYBRID_STRATEGY=legacy_hybrid` (or remove the line) and restart `uvicorn`. Zero DB or frontend migrations needed.
