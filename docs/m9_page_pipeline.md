# M9 — Single-Page Recognition and Transliteration Pipeline

## End-to-End Flow

```text
PNG/JPEG Upload (client-side preview, zero auto-upload)
  → Explicit "Extract Urdu" → POST /api/ocr/extract
      → Magic-byte, extension, size (≤10 MB), & dimension (≤4096 px) validation
      → Deterministic Pillow preprocessing (P0–P5; P0 recommended for Doc AI)
      → Provider execution:
          • Sarvam Document AI Parse (guarded by ALLOW_DOCUMENT_OCR, ₹0.50/page ex-GST)
          • Tesseract Local Urdu (`-l urd --psm 6 -c tessedit_create_tsv=1`, ₹0.00)
      → Cautious poetry layout reconstruction (layout.py)
          • Flags headers / page numbers / footers without silent deletion
          • Preserves provider-native 2-line paragraph blocks as couplets
          • Warns instead of forcing pairs when geometry is ambiguous
  → Side-by-side Image + Editable RTL Nastaliq Transcription
      • Reset to Raw OCR / Reconstructed layout
      • Separate couplets with blank lines
  → Explicit "Transliterate Page" → POST /api/page/transliterate
      → Couplet-aware chunker (`max_lines=2`, `max_chars=600`, ≤24 chunks/page)
      → Sequential frozen M8 hybrid pipeline (0.5s pacing in hybrid mode)
      → Per-chunk status & partial recovery (failed chunk never discards succeeded chunks)
  → 3-Script Reading Edition + Export (Copy all, UTF-8 `.txt`, Print-friendly `.html`)
```

## Module Map
- `backend/app/ocr/schemas.py` — Typed Pydantic v2 contracts (`OcrDocument`, `OcrPage`, `OcrBlock`, `OcrLine`, `OcrWord`, `BoundingBox`, `OcrWarning`, `PreprocessingResult`, `OcrProvider`, `OcrProcessingStatus`).
- `backend/app/ocr/base.py` — `OcrProviderBase` protocol, filename sanitizer, and strict image byte validator.
- `backend/app/ocr/preprocessing.py` — Deterministic Pillow-only variants: `P0` (identity), `P1` (grayscale + autocontrast), `P2` (2× LANCZOS), `P3` (3× LANCZOS + conservative unsharp mask), `P4` (conservative local mean threshold), `P5` (projection-variance skew detection & deskew only when gain ≥ 1.08×).
- `backend/app/ocr/sarvam_document_ai.py` — Server-side async job submit → bounded poll → JSON results parser. Never fabricates confidence values, never silently falls back to Tesseract.
- `backend/app/ocr/tesseract_local.py` — Offline subprocess wrapper with temp-file cleanup and real TSV word confidences (`conf < 0` stored as `null`).
- `backend/app/ocr/layout.py` — Non-destructive role tagging and cautious couplet grouping.
- `backend/app/ocr/evaluation.py` — Levenshtein CER/WER (exact & NFC-normalised), line count diffs, Urdu diacritic retention counters, and root-cause attribution (`ocr_error`, `layout_error`, `transliteration_error`, `ok`).
- `backend/app/api/page.py` — `POST /api/ocr/extract` and `POST /api/page/transliterate` (couplet-preserving sequential chunker).
- `frontend/src/features/page/` — `PageWorkspace.tsx`, `PageUpload.tsx`, `EditableTranscription.tsx`, `PageExport.tsx`.

## Security, Privacy & Budget Guardrails
- `ALLOW_DOCUMENT_OCR` defaults to `false` in `backend/app/config.py`; enabled only in gitignored local `.env` for owner-authorised testing.
- `GET /api/health` exposes only safe booleans (`doc_ai_ocr_enabled`, `tesseract_available`, `tesseract_urdu_ready`, `ocr_max_file_bytes`).
- External upload requires explicit user click on **Extract Urdu** with a visible Sarvam external-processing disclosure.
- Zero poetry text is stored in `localStorage`.
- Temporary Tesseract input files are unlinked immediately in a `finally` block.
- `scripts/run_m9_scans.py` hard-blocks `scan_04.png` and enforces a ₹25.00 ex-GST M9 ceiling.
