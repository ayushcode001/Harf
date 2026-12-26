# M9.1 — Urdu Nastaliq OCR Feasibility Research

## Evaluated Candidates

### 1. Sarvam Document AI Parse (Selected Primary Cloud Provider)
- **Endpoint**: `POST /doc-ai/v1/job/parse` via installed `sarvamai==0.1.52` SDK (`client.doc_ai.parse`, `get_status`, `get_results`).
- **Urdu support**: `language="ur-IN"`, `output_format="json"`, `content_type="printed"`, `auto_orient=True`.
- **Formats & limits**: Verified via live `client.doc_ai.get_capabilities()`: accepts `image/png`, `image/jpeg`, `image/tiff`, `image/webp`, `application/pdf`; max 20 pages per parse request (500 source pages / 512 MB cap).
- **Pricing**: ₹0.50/page ex-GST (introductory Pay-as-you-go/Pro/Growth; Business ₹0.375/page).
- **Live SDK quirks discovered empirically**:
  1. Sending `text_layout=True` on raster PNG/JPEG images without an embedded PDF digital text layer fails with HTTP 400 `TEXT_LAYOUT_REQUIRES_DIGITAL_TEXT`. Solution: omit `text_layout` for raster page uploads.
  2. Sending `include="boxes"` on `get_results(...)` for a `parse` job fails with HTTP 400 `UNKNOWN_INCLUDE` (that flag applies only to `extract` jobs). Solution: call `get_results(job_id, format="json")`; block bounding boxes (`bbox_norm` and `coordinates`) are returned natively.
- **Confidence values**: `parse` JSON results do not expose per-block confidence scores. Harf stores `confidence: null` and never fabricates values.
- **Controls**: Server-side `ALLOW_DOCUMENT_OCR` defaults to `false` in committed configuration.

### 2. Tesseract OCR + Official `urd.traineddata` (Selected Offline Baseline)
- **Environment**: Local Tesseract `v5.4.0.20240606` (`C:\Program Files\Tesseract-OCR\tesseract.exe`).
- **Language model**: Official `tesseract-ocr/tessdata_best` `urd.traineddata` (Apache 2.0, `7,994,323` bytes, SHA-256 `65AF3F6E50A3C3DF15D7B405AAB5D467E53433207745C8F5BE5B8FF1A58A67C8`), stored in gitignored `local_cache/tessdata/urd.traineddata`.
- **Integration quirk discovered**: Passing `--tessdata-dir local_cache/tessdata` with positional `tsv` fails with `read_params_file: Can't open tsv`. Passing `-c tessedit_create_tsv=1` instead emits valid word-level TSV with real confidences cleanly.
- **Suitability**: Completely offline and free (₹0.00), valuable as a local baseline and fallback, but Nastaliq ligature accuracy on low-resolution scans (~292–342px wide) is substantially lower than Sarvam Document AI (~40–54% normalized CER vs Doc AI output, ~42–51% mean word confidence).

### 3. UTRNet (Documented, Not Adopted)
- **Reference**: ICDAR 2023 (`arXiv:2306.15782`, `github.com/abdur75648/UTRNet-High-Resolution-Urdu-Text-Recognition`).
- **Licence**: `CC BY-NC-SA 4.0` (strictly non-commercial).
- **Assessment**: Requires PyTorch, large pretrained weights, and GPU-oriented inference setup. Disproportionate complexity and non-commercial restriction for this hackathon milestone. Skipped without downloading weights.

## Decision Summary
Use **Sarvam Document AI Parse** (`P0` original image, `language="ur-IN"`, `output_format="json"`) as the primary single-page OCR provider (opt-in via `ALLOW_DOCUMENT_OCR`), with **local Tesseract (`urd.traineddata`)** as the zero-cost offline baseline and comparison engine. Keep human inspection and editing mandatory between OCR extraction and transliteration.
