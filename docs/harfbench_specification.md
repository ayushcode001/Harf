# HarfBench Specification (v1.0)

*Typed Pydantic v2 schema: [dataset.py](../evaluation/schemas/dataset.py) (compatible with M2 IR in [ir.py](../backend/app/schemas/ir.py)).*

## 1. Purpose & Private Data Isolation
- Private source pack: `data/private/Harf_Reference/` (immutable, gitignored).
- Derived local artefacts: `data/private/harfbench/{derived,reviews,reports}/` (gitignored).
- Never commit private verses, screenshots, raw outputs, or non-aggregate private reports.
- Public synthetic smoke fixtures: `evaluation/fixtures/synthetic_dataset.json` and `synthetic_predictions.json` (author-created only; **never** represent real Harf accuracy).

## 2. Review Statuses (Supplied != Verified Gold)
`UNREVIEWED` → `NEEDS_REVIEW` → `ACCEPTED` | `ACCEPTED_WITH_VARIANTS` | `DISPUTED` | `EXCLUDED`.
Structural validation never promotes a sample to `ACCEPTED`. Only explicit human review does.

## 3. Split Policy & Leakage Prevention
- Existing 57-couplet private collection is treated strictly as a **development resource**.
- Previously inspected poem groups (`S07`, `S09`, and entire ghazals `G02`, `G04` — 20 couplets total) are locked `development` so sibling couplets from inspected ghazals cannot leak into held-out splits. Remaining groups (37 couplets) stay `unassigned` pending provenance and overlap checks.
- `audit-splits` detects exact duplicates, NFC/diacritic-stripped normalised duplicates, near-duplicate pairs (token Jaccard ≥ 0.75), poem-group split leaks, and overlap with `dev_sher.json`.
- **Adding a fresh blind held-out set** (target: 30–50 human-reviewed couplets):
  1. Source from clearly licensed / public-domain editions *unseen* during development.
  2. Assign unique `poem_group_id` per poem/ghazal (never mix couplets of one poem across splits).
  3. Run `audit-splits --dev-fixture data/fixtures/dev_sher.json` and require exit code `0`.
  4. Review and approve every gold record via `export-review` / `import-review` before reporting headline metrics.
