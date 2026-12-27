# Development Roadmap

**Build window**: 25–30 December 2026 | **Feature freeze**: 29 December 2026 | **Cutoff**: 12:00 AM IST on 30 December 2026 (final verification & submission day: 30 Dec per project schedule — verify exact portal cutoff before submitting).

| Date | Milestones | Key Deliverables |
| --- | --- | --- |
| **25 Dec** | **M0, M1, M2** | Repo/env/CI/Sarvam check; prior art & licensing; formal linguistic spec & IR schema |
| **26 Dec** | **M3, M4** | 30–50 human-reviewed sher dataset (split by poem); B0/B1/B2 baselines & error analysis |
| **27 Dec** | **M5** | Hybrid transliteration engine (candidates, disambiguation, validation, deterministic renderers) |
| **28 Dec** | **M6, M7** | Held-out evaluation & regression tests; minimal literary web UI |
| **29 Dec** | **M8 (freeze)** | Deployment / reproducible demo, README, video, product feedback, feature freeze |
| **30 Dec** | Final checks | Final verification and submission |

## Milestone Breakdown

- **M0 — Environment & repository setup**: Audit, venv, structure, skills, security, CI, Sarvam 105B smoke test. *(Completed — `d1a49b6` pushed to GitHub)*
- **M1 — Prior art & linguistic resources**: Survey systems, papers, libraries, lexicons, licensing, limitations, and architecture feasibility. *(Completed — see `docs/research/README.md`)*
- **M2 — Linguistic specification**: Vowel inventory, Izāfat & compound rules, Romanisation, shared pronunciation schema. *(Completed — `88111ba`)*
- **M3 — Evaluation dataset**: Sourced, human-reviewed, annotated, poem-level dev/test split, metrics. *(Completed infrastructure — HarfBench v1.0, adapter, review TSV, 4-layer metrics, CLI, synthetic tests; human review of private pack pending)*
- **M4 — Baselines**: Rule-based (`E0`/`E1`), direct `sarvam-105b` (`E2`), vocalisation-first (`E3a`/`E3b`), Prism & Token Factory pilots, error analysis. *(Completed — local commit; spent ₹0.712871 ex-GST)*
- **M5 — Hybrid transliteration engine**: L1+L2 SQLite lexicon (`8,623` readings, `71.52%` private token coverage), compact `r`/`b` selector (`deepseekv4.1-flash-1017`), L3 isolated fallback, dual-script deterministic renderers, `POST /api/transliterate`, 12-case Prism order test. *(Completed — local commit; spent ₹0.404352 ex-GST)*
- **M6 — Evaluation & refinement**: Fallback preservation fix (`M6.1`), provenance auditing (`M6.2`), Tier B recovery + MWE index (`13,811` readings, `215` MWEs, `78.22%` private token coverage), lemma-backed morphology, contrastive boundary selection (`29/32` `deepseekv4.1-flash-1017`, exact `dev_sher` match on `R5_contrastive_ds`), clean-room P2 DP prosody check, backward-compatible API diagnostics. *(Completed — local commit; spent ₹0.669678 ex-GST; human review of private pack still pending)*
- **M7 — User interface**: Recommended Blend React 19 reading UI (light ivory/burgundy + dark graphite/emerald), Stacked/Line-by-Line toggle, script visibility filter, backend-driven connector annotations, live `contrastive_enabled=true` API integration (`POST /api/transliterate`). *(Completed — local commit; spent ₹0.057782 ex-GST)*
- **M8 — Context-aware Izāfat & Persian grammar**: 110-case Izāfat suite, `I1` word-final explicit Izāfat (`ۂ`, `ۂ`, `هٔ`, trailing zer), `I2` Persian plural `ہائے → -hā-e- / -हा-ए-`, `I4` joint phrase selector (`90/110 (81.8%)`, `F1=0.882`, `PP=8/8`, `exp=7/7`, -26.6% cost), rejected `I7`, live verified on `dev_sher`/`REG01`/`REG02`. *(Completed — local commit `cd7155e`; spent ₹3.367324 ex-GST)*
- **M9 — Page-to-Poetry (Single-Page Nastaliq OCR & E2E Edition)**: `backend/app/ocr/` (Sarvam Document AI Parse + Tesseract `urd.traineddata` baseline + Pillow `P0`–`P5` + cautious poetry layout), `/api/ocr/extract` + couplet-chunked `/api/page/transliterate`, React **Page** mode with side-by-side editable Nastaliq & UTF-8 `.txt`/`.html` export. Authorised `scan_03`/`01`/`02` run (`scan_04` reserved). *(Completed — local commit; spent ₹3.946732 ex-GST)*
- **M9.6-D1 — Three-Script Corpus Audit & Linguistic Resource Discovery**: Evaluation-only monotonic DP aligner (`evaluation/corpus_alignment.py`), offline read-only audit (`scripts/audit_rekhta_corpus.py`), 9 Excel-compatible private review sheets (`00`–`08`), 20 synthetic unit tests, aggregate-only docs (`docs/rekhta_corpus_audit.md`, `docs/rekhta_alignment_feasibility.md`, `docs/linguistic_memory_feasibility.md`). *(Completed offline — `₹0.00` spend; `1,766/1,766` remain `pending` / `api_permitted: false` / `unassigned`)*
- **M9.6-D2 — Linguistic Memory Prototype Integration**: Audited `harf_memory.py` + `Harf71.xlsx` (exact bit-for-bit reproduction), production candidate coverage, `gram_full` retrieval (`22/22`, `0` leaks), and `104`-row discovery queue. *(Completed offline — `6f7e6e4`, `₹0.00` spend)*
- **M9.6-D3 — Lexicon Integrity & Memory Refinement**: Full read-only `13,824`-row DB audit (`5` non-word symbols unusable; empty Tier B Deva intentional), oracle recall & `exp_l0`–`exp_l4` (`exp_l2` morph `+3.77` pts usable, `0` pruning loss), 15-word defect diagnostics, `100`-item implicit-Izāfat-first `discovery_review_queue_v2.tsv`, `R0`–`R5` retrieval baselines, `l3_fallback_cache` surface-only audit. *(Completed offline — `cc4304a`, `₹0.00` spend)*
- **M9.6.2 — Production Linguistic Repairs & Context-Safe Caching**: `U+0360` Roman fix, `ئی` single-vowel & `-nā`/`-nī`/`-ne` halant & initial `ا` renderer fixes, `Tier C` quarantine replacement DB (`lexicon_m9_6_2.sqlite3`, `13,871` rows, `120` `L1`, `67` `Tier C`, number words preserved), flagged safe morphology (`84.55%` usable / `68.29%` both-script oracle) + canonical dedupe (`1.22` mean cands), context-safe v2 L3 caches (`0` collisions). *(Completed offline — `₹0.00` spend)*
- **Final Polish & Submission**: Decide DB swap (`lexicon_m9_6_2.sqlite3`) & `ENABLE_MORPH_CANDIDATES=true`, human review of `discovery_review_queue_v2.tsv` & `Harf71.xlsx`, single blind `scan_04.png` eval (owner-authorised), live demo/video, submission. *(Next)*
