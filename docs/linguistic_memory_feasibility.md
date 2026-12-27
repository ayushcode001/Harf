# Linguistic Memory & Dynamic Few-Shot Feasibility (M9.6-D1)

> **Status**: Planning and feasibility assessment only. **No retrieval, prompt injection, lexicon import, or fine-tuning has been implemented.** Zero corpus text has been sent to external APIs. `approved_examples = 0` and `api_permitted_examples = 0` across every category.

## 1. Category-by-Category Feasibility Matrix

Counts below derive from offline structural auditing (`data/private/rekhta_analysis/aggregate_public_summary.json`). Unverified counts marked `0` indicate categories that **cannot** be reliably identified without human grammatical review (no fabricated counts).

| Category | Raw Occ. | Unique | Poems | Poets | Approved | API Permitted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `implicit_izafat` | `478` | `417` | `123` | `3` | `0` | `0` |
| `explicit_izafat` | `59` | `55` | `43` | `2` | `0` | `0` |
| `negative_izafat` | `0` *(500 candidates queued)* | `0` | `0` | `0` | `0` | `0` |
| `chained_izafat` | `41` | `41` | `31` | `2` | `0` | `0` |
| `persian_compounds` | `219` | `134` | `100` | `2` | `0` | `0` |
| `atf` | `84` | `53` | `57` | `2` | `0` | `0` |
| `homographs` | `93` | `93` | `60` | `2` | `0` | `0` |
| `poetic_contractions` | `0` *(manual review)* | `0` | `0` | `0` | `0` | `0` |
| `classical_pronunciation` | `0` *(manual review)* | `0` | `0` | `0` | `0` | `0` |
| `nasalisation` | `1,971` | `389` | `144` | `3` | `0` | `0` |
| `aspirated_consonants` | `1,513` | `347` | `143` | `3` | `0` | `0` |
| `nuqta_distinctions` | `1,403` | `523` | `144` | `3` | `0` | `0` |
| `persian_plural` (`ہائے`) | `1` | `1` | `1` | `1` | `0` | `0` |
| `poetic_inversion` | `0` *(manual review)* | `0` | `0` | `0` | `0` | `0` |
| `takhallus` | `10` | `3` | `10` | `2` | `0` | `0` |
| `vowel_final_izafat` | `85` | `28` | `56` | `2` | `0` | `0` |

## 2. Proposed Leakage-Safe Split Design (Planning Only)

Original `split` fields remain `unassigned` in `data/private/rekhta_review/`. Exact and near-duplicate poem pairs (Jaccard ≥ 0.50; `3` clusters merged via union-find) are always forced into the **same** split cluster. The single previously manually inspected Ahmad Mushtaq ghazal is forced into `dev` only.

| Plan | `example_bank` | `dev` | `held_out_eval` | Notes |
| --- | ---: | ---: | ---: | --- |
| **Stratified poem-level (~70/15/15)** | `98` | `21` | `25` | Irfan Siddiqi split by cluster; Ahmad Mushtaq in `dev`; all 5 Shakeb Jalali in `held_out_eval` |
| **Author-held-out alternative** | `138` (Irfan) + `1` (Ahmad dev) | *(dev-only)* | `5` (Shakeb) | Tests unseen-poet generalisation |

`data/private/Harf_Reference/scan_04.png` remains **completely separate** from every split above.

## 3. Recommended Strategy: Dynamic Few-Shot Retrieval > Fine-Tuning

**Recommendation**: **Prioritise curated human-approved lexicon expansion + local dynamic few-shot retrieval** (only *after* owner approval & API-permission gating), **not** fine-tuning.

1. **Insufficient multi-author diversity for fine-tuning**: `95.8%` of ghazals (`138/144`) are by a single modern poet (Irfan Siddiqi). Fine-tuning risks overfitting to one poet's diction and to Rekhta's non-canonical `T`/`D` and mixed `ā`/`aa` conventions.
2. **High leverage from small human-reviewed lexicon additions**: Adding verified readings for just the top `100`–`250` unknown forms could theoretically lift token coverage from `79.95%` (`84.09%` w/ morph) to **`87.11%`–`90.00%`** (`91.25%`–`94.14%` w/ morph) — **zero extra inference tokens or runtime latency!**
3. **Strong example density for retrieval**: Once human-reviewed & cleared, `implicit_izafat` (`417` unique), `chained_izafat` (`41`), `persian_compounds` (`134`), `atf` (`53`), and `homographs` (`93`) provide abundant structured examples for compact boundary/pronunciation disambiguation.
4. **Hard-negative & Persian-plural gaps**: `negative_izafat`, `poetic_inversion`, and `poetic_contractions` need explicit human annotation (starting with `00_prioritised_review_queue_100.tsv` and `05_negative_izafat_candidates.tsv`). Persian plural `ہائے` (`1` hit) should stay covered by the existing M8 rule/M8 suite.
5. **Licensing & permission gate**: No corpus item may enter an external LLM prompt unless the owner explicitly flips both `review_status` and `api_permitted`, and only after checking source terms/attribution constraints.

## 4. Suggested Next Steps (Requires Owner Review First)

1. Owner reviews `data/private/rekhta_analysis/review/00_prioritised_review_queue_100.tsv` (and corrects any `T`/`D` or `aa`/`ii`/`uu` forms to Harf canonical standard).
2. Decide which subset (if any) of approved readings may enter local curated `L1` (offline only, zero external API exposure).
3. Decide whether any permission-cleared subset is eligible for dynamic few-shot retrieval experiments in a future milestone.
4. Keep `scan_04.png` strictly reserved for its single blind evaluation.
