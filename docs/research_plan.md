# Research Plan

## Central Research Question

Can contextual linguistic reasoning combined with deterministic script rendering improve the pronunciation fidelity of Urdu poetry transliteration compared with conventional rule-based and direct LLM approaches?

## Proposed Baselines

| ID | Description | Purpose |
| --- | --- | --- |
| **B0** | Dictionary and rule-based transliteration | Non-LLM baseline highlighting implicit vowel & Izāfat limits |
| **B1** | Direct `sarvam-105b` prompting | End-to-end flagship LLM baseline |
| **B2** | Independent Token Factory model | Secondary-model comparison and disagreement analysis |
| **B3** | Hybrid linguistic pipeline | Lexical candidates + contextual disambiguation + deterministic rendering |
| **B4** | Optional prosody-assisted hybrid approach (P2) | Bahr/Taqti-assisted ranking if time permits |

## Milestone Research Activities

- **M1 (Completed)**: Prior art survey, lexicon/licence audit, prosody feasibility, Sarvam product inventory, ablation/dataset design — see [docs/research/README.md](research/README.md).
- **M2**: Formalise spelling, vowel, Izāfat, compound, and Romanisation rules + shared representation schema.
- **M3**: Curate 30–50 human-reviewed couplets (HarfBench), split by poem, record provenance.
- **M4**: Run E0–E2 baselines & verify `sarvam-prism` / Token Factory (`deepseekv4.1-flash-1017`, `glm5.3-flash`) on dev set; error taxonomy analysis.
- **M5**: Build E3–E5 hybrid pipeline with deterministic dual-script renderers.
- **M6**: Evaluate E5 (and optional E6–E9) on held-out split, add regression tests, compute cost & latency per sher.
