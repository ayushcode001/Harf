# M9 — Error Analysis & Operational Lessons

## 1. Real Bugs Caught & Fixed During M9
1. **Tesseract `--tessdata-dir` TSV failure**: Invoking Tesseract with positional `tsv` alongside a custom `--tessdata-dir` failed silently (`read_params_file: Can't open tsv`), returning 0 characters across all 12 initial runs. Fixed by passing `-c tessedit_create_tsv=1`.
2. **Sarvam Document AI `text_layout=True`**: Rejected raster PNG uploads with HTTP 400 `TEXT_LAYOUT_REQUIRES_DIGITAL_TEXT`. Fixed by omitting `text_layout` for image uploads.
3. **Sarvam Document AI `include="boxes"`**: Rejected `parse` result fetches with HTTP 400 `UNKNOWN_INCLUDE` (extract-only flag). Fixed by calling `get_results(job_id, format="json")`; bounding boxes arrive natively. Note: the first completed test job cost ₹0.50 ex-GST and is accounted for in `docs/budget.md`.
4. **Layout couplet flattening**: On `scan_03.png`, Sarvam Document AI returned 5 exact 2-line paragraph blocks, which our initial layout module flattened into 10 ungrouped lines because per-line bboxes were absent. Fixed in `layout.py` to cautiously preserve provider-grouped 1–2 line blocks (`block_grouped_couplets`).

## 2. Observed Failure Modes & Honest Limitations
- **Low-res Nastaliq Tesseract accuracy**: At 292–342px width, Tesseract `urd.traineddata` (`tessdata_best`) diverges sharply from Sarvam Document AI (`CER_norm` 0.40–0.54, `WER_norm` 0.82–0.85, word confidence 42–51%). Preprocessing variants `P2`/`P3`/`P4` did not improve `scan_03` `psm=6` accuracy.
- **Inconsistent provider block granularity**: While `scan_03` produced 5 clean couplet blocks, `scan_01` (12 lines) and `scan_02` (11 lines) each arrived as a single block. Harf intentionally avoids blindly pairing every 2 lines; manual blank-line separation in the editable Nastaliq box remains important.
- **Rare poetic diacritics omitted by OCR**: Sarvam Document AI `P0` retained `noon_ghunna_letter` (`ں`) reliably across all 3 pages (9/22/9 occurrences), but recovered zero short-vowel marks (`zabar`/`zer`/`pesh`), zero `takhallus` marks (`ؔ`), and only one combining hamza on `scan_02`. Human review in the editable editor protects subtle marks like poetic pen names.
- **Compact-selector length drift on large chunks**: Feeding 5–6 line chunks (45–55 tokens) to the frozen M8 compact selector caused array-length drift on 6/7 chunks (14.3% `hybrid_ok`). Switching the **default page chunk size to 2 lines (1 couplet)** raised `hybrid_ok` to **13/17 (76.5%)** with **0 failed chunks** and **0 unresolved tokens**, without modifying M8.
- **Remaining 4 degraded chunks (2-line run)**:
  - `scan_01` chunk 5: `out_of_range_r_index:1:1(max=1)`
  - `scan_02` chunk 3: `invalid_r_length:16!=17` (`compact_selector_partial_r_invalid_preserved_b`)
  - `scan_03` chunk 0: `out_of_range_r_index:1:1(max=1)`
  - `scan_03` chunk 4: degraded fallback with empty warning list (investigate if M8 selector is un-frozen in M10).
- **Human verification pending**: True OCR CER/WER, missing diacritics, and end-to-end transliteration fidelity await the project owner's manual review of `data/private/m9_page_review/page_review_sheet.tsv`.
