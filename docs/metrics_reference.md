# Metrics Reference (HarfBench v1.0)

*Implemented in [core.py](../evaluation/metrics/core.py). Four independent layers are **never** collapsed into one composite score.*

## Formulas & Edge Cases
- **CER** = `(S + D + I) / N` — reported separately for **Unicode code points** and **extended grapheme clusters (`\X`)**; **never capped at 100%**. Empty reference (`N = 0`) returns `available = false` (`zero_denominator`).
- **WER** = `(S + D + I) / N` over whitespace-delimited tokens; never capped at 100%.
- **Izāfat Precision** = `TP / (TP + FP)` (`no_predicted_izafat` if `TP + FP = 0`).
- **Izāfat Recall (End-to-End)** = `TP / (TP + FN)` where abstentions (`UNRESOLVED`) on gold-positive Izāfat **count as missed positives (`FN`)**.
- **Izāfat Selective Recall** = `TP / (TP + FN_non_abstained)` (reported separately so abstentions never inflate end-to-end recall).
- **Izāfat F1** = `2·TP / (2·TP + FP + FN)`.
- **Coverage** = `resolved_eligible / total_eligible`.
- **Selective Accuracy** = `correct_resolved / resolved_eligible`.
- **End-to-End Accuracy** = `correct_resolved / total_eligible`.

## Four Layers
- **Layer A — Orthographic**: exact line/sher match, NFC-equivalent match, code-point & grapheme CER, WER, word accuracy, script compliance, Roman diacritics, nuqta (`U+093C`), punctuation.
- **Layer B — Phonological**: verified phonemic sequence match, accepted Roman variants (with explicit opt-in equivalence flags kept separate from exact match!), Roman `ñ` nasalisation, IR cross-script consistency. Token-level `short_vowel_accuracy`, `long_vowel_accuracy`, and `consonant_distinction_preservation` report `available = false` until verified token-level gold annotations exist.
- **Layer C — Grammatical**: **source-aligned `(line_id, from_token_id, to_token_id)`** boundary evaluation (never raw hyphen counts!): Izāfat P/R/F1, explicit preservation, implicit recovery, false insertion rate, `COMPOUND`, `ATF`, `SPACE`, `UNRESOLVED` rate, and 5×5 confusion matrix.
- **Layer D — Structural**: misra/sher preservation, missing/added/duplicated/reordered tokens, cross-line leakage, invalid candidate refs, source span consistency, script leakage, and traceable written `و` (`connector_token_id`) preservation.
