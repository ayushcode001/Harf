# Human Annotation & Review Guidelines

Practical workflow for reviewing HarfBench samples in **Excel** or **LibreOffice Calc**.

## 1. Export Review Sheet (PowerShell)
```powershell
.venv\Scripts\python.exe -m evaluation.cli export-review `
  --dataset data/private/harfbench/derived/harfbench_raw.json `
  --output data/private/harfbench/reviews/review_sheet.tsv
```
The TSV uses **UTF-8 with BOM** and neutralises leading formula characters (`=`, `+`, `-`, `@`) so spreadsheets cannot execute formulas. Original raw strings remain unmodified in JSON.

## 2. How to Review Each Row
1. Keep `sample_id`, `sher_id`, `line_id`, `urdu_input`, `supplied_devanagari`, and `supplied_roman` **intact**.
2. Inspect `review_flags` first (prioritise `manual_reading_check`, `double_vowel_variant`, `roman_case_ambiguity`, `izafat_mismatch`, `atf_mismatch`, `compound_ambiguity`, `unexpected_script_character`, `takhallus_mark`, `uncertain_nasalisation`, `punctuation_difference`).
3. Note: **`S07-C01-L1` (`mary`) must be verified manually against the edition — never auto-repair.**
4. Enter any edits in `corrected_devanagari` / `corrected_roman`, pipe-separated alternatives (`var1 | var2`) in `accepted_variants`, and set `reviewer_decision` to one of:
   - `ACCEPTED` — reference matches intended reading.
   - `ACCEPTED_WITH_VARIANTS` — primary accepted plus alternate valid readings listed.
   - `NEEDS_REVIEW` — deferred pending edition check.
   - `DISPUTED` — credible disagreement exists (requires `reviewer_notes`).
   - `EXCLUDED` — unusable (requires `exclusion_reason`).
5. Save as **UTF-8 TSV** (tab-delimited).

## 3. Import & Validate Decisions
```powershell
.venv\Scripts\python.exe -m evaluation.cli import-review `
  --dataset data/private/harfbench/derived/harfbench_raw.json `
  --review-tsv data/private/harfbench/reviews/review_sheet.tsv `
  --output data/private/harfbench/derived/harfbench_reviewed.json `
  --reviewer owner
```
Unreviewed/blank rows remain unapproved automatically.
