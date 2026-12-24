---
name: linguistic-evaluation
description: >-
  Guides benchmark dataset construction, train/dev/test separation, data-leakage
  prevention, metric definitions, error taxonomy, and reproducible reporting for
  Harf. Activate when designing datasets, evaluation scripts, baselines, or
  reporting experimental results.
---

# Linguistic Evaluation & Research Integrity

## Benchmark Discipline
1. **Never count development fixtures as held-out evaluation** (`data/fixtures/dev_sher.json`
   is strictly development-only).
2. **Split by poem**, not by couplet/line, and check for duplicate or
   near-duplicate leakage across splits.
3. **Independent ground truth**: never treat unreviewed LLM-generated outputs
   as gold references. Record source provenance, reviewer status, and licensing.
4. **Copyright compliance**: do not scrape or redistribute protected literary
   collections without permission.

## Metrics & Baselines
- Baselines: `B0` rule/dictionary, `B1` direct `sarvam-105b`, `B2` independent
  Token Factory model, `B3` hybrid pipeline, `B4` optional prosody-assisted.
- Metrics: CER, word accuracy, Izāfat P/R/F1, vowel accuracy, nasalisation,
  nuqta preservation, compound boundary accuracy, Roman diacritic accuracy,
  cross-script consistency, verse preservation, abstention rate, latency,
  cost per sher.
- Clearly distinguish **aspirational targets** (e.g., Izāfat F1 ≥ 0.90) from
  **measured results** in every report.
- Ensure every reported score is reproducible from a recorded command, dataset
  version, and model identifier.
