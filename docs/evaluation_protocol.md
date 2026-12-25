# Evaluation Protocol

## Metrics

- Character Error Rate (CER)
- Word-level accuracy
- Izāfat precision, recall, and F1
- Short/long vowel accuracy
- Nasalisation (`Noon Ghunna`) accuracy
- Nuqta preservation
- Compound boundary accuracy
- Roman diacritic accuracy
- Cross-script consistency (Devanagari ↔ Roman Urdu)
- Verse structure preservation (misra / sher boundaries)
- Abstention and unresolved rates
- Latency (ms per sher)
- Estimated API cost (INR per sher)

## Aspirational Targets (NOT Measured Claims)

| Metric | Target | Status |
| --- | --- | --- |
| Izāfat F1 | ≥ 0.90 | Unmeasured |
| Vowel accuracy | ≥ 95% | Unmeasured |
| Word accuracy | ≥ 95% | Unmeasured |
| Compound boundary accuracy | ≥ 95% | Unmeasured |
| Verse preservation | 100% | Unmeasured |

## Dataset & Leakage Prevention

See full ablation ladder (`E0–E10`), exact denominators, and error taxonomy in [docs/research/07_experiment_design.md](research/07_experiment_design.md), HarfBench v1.0 schema & split rules in [docs/harfbench_specification.md](harfbench_specification.md), metric formulas in [docs/metrics_reference.md](metrics_reference.md), reviewer steps in [docs/annotation_guidelines.md](annotation_guidelines.md), and error codes in [docs/error_taxonomy.md](error_taxonomy.md).

- **Initial goal**: 30–50 human-reviewed couplets (stretch: 100–200 if quality permits).
- **Do not download datasets during M0/M1.**
- Separate development and held-out test examples **by poem**.
- Deduplicate and check near-duplicate overlap across splits.
- `data/fixtures/dev_sher.json` is strictly a development fixture and must never appear in held-out scores.
- Never treat model-generated outputs as independently verified ground truth.
- Record source citation, annotator review status, and redistribution/copyright status for every entry.
