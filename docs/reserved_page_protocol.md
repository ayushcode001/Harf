# Reserved-Page Blind Evaluation Protocol (Frozen Pre-Holdout)

This document defines the reproducible, single-pass blind evaluation procedure for a reserved Urdu poetry page (e.g., `scan_04.png`). **During M9.6, `scan_04.png` was NOT inspected, opened, hashed, OCR'd, or transmitted.**

## Pre-Conditions
1. Explicit written authorisation from the project owner for the target image.
2. Clean Git working tree on the frozen commit (`git rev-parse HEAD`).
3. Both `ALLOW_DOCUMENT_OCR=true` and `ALLOW_LIVE_INFERENCE=true` set locally in gitignored `.env` only.
4. Target output directory must be **new or empty** under gitignored `data/private/` (`run_reserved_page_eval.py` refuses to overwrite existing first-pass artifacts).

## Reproducible PowerShell Command (Run Only When Authorised)
```powershell
.venv\Scripts\python.exe scripts\run_reserved_page_eval.py `
  --image data\private\Harf_Reference\scan_04.png `
  --out-dir data\private\blind_eval_scan_04_v1 `
  --run-label scan_04_blind_v1 `
  --cold-cache `
  --authorize-blind-run
```

To additionally evaluate the transliteration stage independently on human-corrected Urdu (stored separately as `02_human_corrected_urdu.json`, leaving `02_first_pass_uncorrected_e2e.json` untouched), pass `--corrected-urdu <utf8_path>` on a subsequent invocation using a **new** `--out-dir`.

## Immutable Artifacts Recorded
1. `01_raw_ocr.json` — Raw Sarvam Document AI Parse (`P0`, `ur-IN`, `json`) output, blocks, warnings, latency, cost.
2. `02_first_pass_uncorrected_e2e.json` — First-pass Devanagari & Roman output from uncorrected OCR (2-line couplet chunks, `hybrid` mode, per-chunk `execution_status` & `degraded_reasons`).
3. `manifest.json` — Timestamp (UTC), Git commit, image SHA-256 (computed only at authorised run time), `cold_cache` flag, OCR provider/preprocessing, hybrid model ID, prompt version, lexicon L1/L2 counts, contrastive settings, wall time, and exact estimated cost.

## Three Separate Evaluation Stages
1. **Uncorrected End-to-End** (`02_first_pass_uncorrected_e2e.json`) — True page-to-poetry performance.
2. **Transliteration-Only on Human-Corrected Urdu** — Isolates linguistic errors from OCR errors.
3. **Subsequent Improved Runs** — Must always write to a new directory; never overwrite `blind_eval_scan_04_v1/`.
