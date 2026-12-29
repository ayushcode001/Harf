# Harf — Release Readiness & Final Submission Pack

**Project**: Harf (`حرف` / `हर्फ़`) — *One language. Three scripts.*  
**Author**: Aayushmaan Patel — IIT Madras (Data Science and Applications)  
**Hackathon**: Sarvam AI Year-End Hackathon 2026 (Resolution 01 — Read More Books)  
**Date**: 29 December 2026 (IST)  
**Status**: **Submission-ready locally** (offline verification complete; reserved blind evaluation `scan_04.png` not executed; local commits ready for owner review before pushing).

---

## 1. Release-Readiness Summary

| Area | Status | Evidence / Notes |
| --- | --- | --- |
| **Core Text Mode** | Ready | Single sher & multi-couplet ghazal transliteration via shared couplet-preserving orchestrator (`poetry_orchestrator.py`) |
| **Page Mode (Single-Page OCR)** | Ready | Upload PNG/JPEG, client preview, opt-in Sarvam Document AI (`ur-IN`) or local Tesseract baseline, side-by-side editable RTL Nastaliq, chunked transliteration, Copy / `.txt` / HTML-escaped printable `.html` export |
| **Offline Mode** | Ready | Works with **zero API credentials**, zero external network calls, and automatic fallback to curated `L1` seed lexicon (`120` readings) when SQLite `L2` DB is absent |
| **AI Hybrid Mode** | Ready (opt-in) | Powered by Sarvam Token Factory (`deepseekv4.1-flash-1017`), gated behind server-side `ALLOW_LIVE_INFERENCE=true` + `SARVAM_API_KEY`; returns clean `503` when disabled |
| **Security & Privacy** | Ready | Server-side `SecretStr` only, `max_retries=0`, explicit timeouts, upload magic-byte/size/dimension validation, HTML-escaped export, zero poetry in `localStorage`, zero raw model IDs in user-facing UI, `data/private/` & `.env` strictly gitignored |
| **Lexicon & Cache Repairs (M9.6.2–M9.6.3)** | Ready | `enable_morph_candidates` & `dedupe_canonical_roman` propagated end-to-end; cross-line `l3_decision_cache` isolation (`line_id` + SHA-256 fingerprint); `use_cache=False` performs zero reads & zero writes; replacement DB `lexicon_m9_6_2.sqlite3` validated side-by-side without overwriting rollback DB |
| **Automated Tests** | Verified | Backend `pytest` + Ruff lint/format, Frontend ESLint + Vitest + TypeScript strict check + Vite production build (exact counts in final milestone report) |
| **Blind Held-Out Benchmark** | Pending (honest) | `scan_04.png` remains strictly reserved and untouched; all published scores are clearly labelled **development measurements** |
| **API Expenditure** | Frozen | Total cumulative spend across M0–M9.6: **₹11.837861 ex-GST** (1,100 credits budget). M9.6-D1 through Release Prep: **₹0.00** |

---

## 2. Exact Local Startup Commands (Windows PowerShell)

### Start Backend (`http://127.0.0.1:8000`)

```powershell
# Offline mode works immediately with no .env or API key required:
.venv\Scripts\uvicorn.exe app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

*Optional local activation of the M9.6.2 replacement lexicon DB (reversible; keeps original `local_cache/lexicon.sqlite3` intact as rollback):*

```powershell
# Add to local gitignored .env (never commit .env):
# LEXICON_DB_PATH=local_cache/lexicon_m9_6_2.sqlite3
# ENABLE_MORPH_CANDIDATES=true
```

### Start Frontend (`http://localhost:5173`)

```powershell
npm --prefix frontend run dev
```

### Run Offline Verification Suite

```powershell
.venv\Scripts\ruff.exe check backend evaluation scripts
.venv\Scripts\ruff.exe format --check backend evaluation scripts
.venv\Scripts\pytest.exe -q
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
```

---

## 3. Two-Minute Demo Storyboard

Use **only public-safe inputs** (`demo_assets/harf_demo_dev_sher.png` and `data/fixtures/dev_sher.json` — never private scans or workbooks).

| Time | Screen / Action | What Viewers See | Purpose |
| --- | --- | --- | --- |
| **0:00–0:15** | Landing view (`http://localhost:5173`) | Calm warm-ivory literary canvas: `Harf حرف`, tagline *"One language. Three scripts."*, crisp intro *"Read Urdu poetry in the script you know."* | Establish identity & problem clearly without clutter |
| **0:15–0:35** | Click **Try an Example** → **Transliterate** (Text Mode, **AI Hybrid** or **Offline** clearly labelled) | Original Urdu Nastaliq (`dir="rtl"`), Devanagari (`Noto Serif Devanagari`), and Roman Urdu (`EB Garamond`) aligned on the same sher | Show core value: one language, three faithfully aligned scripts |
| **0:35–0:55** | Hover/click `-e-` / `-ए-` Izāfat & `-` compound connectors | Inline calm explanation panel showing the Urdu word pair (`جنبش` / `لب`, `خوں` / `شدن`) and plain-language evidence (no raw jargon) | Prove Harf recovers implicit grammar instead of naive character mapping |
| **0:55–1:10** | Toggle **Line-by-Line**, **Roman/Devanagari** script filter, **A+ / A−** optical size, and **Dark Mode** | Graphite/emerald dark theme, interlinear reading, independent optical scaling across Nastaliq/Devanagari/Roman | Showcase crafted literary reading UX & accessibility |
| **1:10–1:38** | Switch to **Page** tab → upload `demo_assets/harf_demo_dev_sher.png` → **Extract Urdu** (Sarvam Document AI) → review editable RTL Nastaliq | Side-by-side scan preview + editable Urdu transcription (zero auto-upload, explicit disclosure) | Demonstrate real page-to-poetry workflow |
| **1:38–1:52** | Click **Transliterate Page** → show chunked 3-script edition & **Printable HTML** / **Download `.txt`** / **Copy all** | Complete shareable three-script edition preserving couplet structure | Show end-to-end "Read More Books" deliverable |
| **1:52–2:00** | Close on the 3-script edition + honest status note | *"Offline mode needs no API key. AI Hybrid is powered by Sarvam Token Factory. Built for readers exploring Urdu literature."* | Memorable, honest closing |

---

## 4. Natural English Voiceover Script (~2 minutes)

> **0:00–0:15**  
> "Millions of people understand spoken Urdu and love classical poetry, yet cannot read the Nastaliq script. Ordinary character-by-character transliteration misses implicit vowels, Izāfat connectors, nasalisation, and classical pronunciations. This is Harf — one language, three scripts."
>
> **0:15–0:35**  
> "Here is a couplet loaded in Text Mode. Notice how Harf never translates Urdu into Hindi or English — it preserves the exact original words, poetic order, and couplet boundaries, rendering Devanagari and Roman Urdu alongside the untouched Nastaliq script."
>
> **0:35–0:55**  
> "When you inspect a highlighted connector, Harf shows why it is there — distinguishing a Persian Izāfat like *jumbish-e-lab* from a hyphenated compound like *ḳhūñ-shudan*, grounded in our shared source-aligned representation rather than brittle string replacement."
>
> **0:55–1:10**  
> "Reading stays calm and comfortable across every script: switch to Line-by-Line view, filter to just the script you need, scale typography independently for Nastaliq and Devanagari, or toggle into the graphite dark theme for night reading."
>
> **1:10–1:38**  
> "And with Page Mode, you can go straight from a scanned poetry page to a readable edition. Harf previews the image locally first, asks before calling Sarvam Document AI, and gives you an editable right-to-left Nastaliq editor so you can verify every line before transliterating."
>
> **1:38–1:52**  
> "One click produces a complete three-script edition processed in bounded couplet chunks, ready to copy, download as UTF-8 text, or export as a clean printable HTML edition."
>
> **1:52–2:00**  
> "Offline mode runs locally with zero API keys, and AI Hybrid is powered by Sarvam Token Factory. Harf — read Urdu poetry in the script you know."

---

## 5. Project Descriptions (Copy-Ready for Submission Form)

### Short Description (1–2 sentences)
Harf (`حرف` / `हर्फ़`) is a context-aware Urdu poetry transliteration engine that converts Nastaliq text and scanned single-page poems into pronunciation-faithful Devanagari and Roman Urdu while preserving the original Urdu, implicit vowels, Izāfat connectors, nasalisation, and couplet structure.

### Detailed Description
Many readers who understand spoken Urdu are locked out of classical Urdu literature because they cannot read the Nastaliq script. Generic character-level transliterators lose implicit vowels, drop Persian Izāfat (`-e-` / `-ए-`) and Atf (`-o-` / `-ओ-`) connectors, flatten nasalisation, and break poetic recitation.

Harf addresses this without translating or paraphrasing poetry:
- **Shared source-aligned IR (`SherIR` / `MisraIR`)**: Immutable NFC Urdu input with exact Unicode code-point spans powers deterministic Devanagari and Roman Urdu renderers from a single linguistic decision layer.
- **Three-level lexical architecture + constrained Sarvam AI**: Combines a curated `L1` poetic lexicon, an open `L2` Urdu SQLite dictionary (`CC BY-SA 4.0`, with quarantined `Tier C` non-words and safe lemma-backed morphology), MWE phrase evidence, and explicit diacritic/postposition rules with source-addressed contextual selection via **Sarvam Token Factory** (`deepseekv4.1-flash-1017`). Offline mode works completely without API keys.
- **Single-page Nastaliq OCR (Page Mode)**: Opt-in **Sarvam Document AI Parse** (`ur-IN`) and local Tesseract baseline with client-side preview, editable RTL transcription, bounded couplet-preserving chunk orchestration (shared identically between Text and Page APIs), and HTML-escaped printable exports.
- **Honest research discipline**: All reported metrics clearly separate development evaluations (`15/16` `hybrid_ok`, `Izāfat F1 = 0.9600`, `Atf 5/5`, `CER_strict = 0.0026` OCR on 32 owner-reviewed dev lines) from blind held-out testing (reserved page `scan_04.png` remains untouched). Total hackathon API spend: **₹11.84 ex-GST** across all milestones.

---

## 6. Final Submission Checklist (Manual Owner Actions)

- [ ] Review local commits on `main` (and verify **zero** `.env`, `data/private/`, `local_cache/`, SQLite DBs, workbooks, `ghazal_urls.txt`, `scripts/harf_rekhta.py`, or `scripts/harf_memory/` are staged).
- [ ] Run `git status` and review screenshots captured during M12 QA.
- [ ] Decide whether to push local commits to `https://github.com/ayushcode001/Harf` and verify GitHub Actions turns green.
- [ ] Record the 2-minute demo using the storyboard & script above (strictly public-safe inputs only — never `data/private/` or `scan_04.png`).
- [ ] Upload video and paste the short/detailed descriptions into the official Sarvam AI Year-End Hackathon 2026 submission portal.
- [ ] Double-check exact portal deadline & required fields (team details, repo URL, demo link, track: Resolution 01 — Read More Books).
- [ ] Optionally post final Discord / social update once submitted.
- [ ] Submit before the cutoff and save confirmation screenshot!
