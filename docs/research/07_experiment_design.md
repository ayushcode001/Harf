# 07 — Experimental Design, Ablations & Metrics

*Designed to isolate one meaningful variable at a time under controlled prompts, model identifiers, and poem-split datasets.*

## 1. Ablation Ladder (E0–E10)

| ID | System Configuration | Variable Isolated | Priority |
| --- | --- | --- | :---: |
| **E0** | Character-level transliteration rules | Floor baseline (no lexicon, no context) | Core |
| **E1** | Lexicon + deterministic rules (`B0`) | Contribution of curated lexical priors | Core |
| **E2** | Direct `sarvam-105b` prompting (`B1`) | End-to-end LLM baseline | Core |
| **E3** | `sarvam-105b` constrained to lexical candidates | Effect of dictionary-constrained inference (RQ5) | Core |
| **E4** | E3 + explicit grammatical boundary classification | Effect of separating `SPACE`/`COMPOUND`/`IZAFAT`/`ATF` (RQ2) | Core |
| **E5** | E4 + shared IR + deterministic dual-script renderers (`B3`) | Effect on cross-script consistency & script purity (RQ4) | Core |
| **E6** | E5 + conditional `sarvam-prism` boundary check | Value of Decisions API on Urdu boundaries (RQ6) | Optional |
| **E7** | E5 + conditional Token Factory (`deepseekv4.1-flash-1017`) | Value of independent secondary verification (RQ6) | Optional |
| **E8** | E5 + *bahr*-aware compatibility scoring (Mode A) | Contribution of classical prosody (RQ3) | P2 |
| **E9** | E5 + ghazal-level multi-couplet context | Value of cross-couplet disambiguation (RQ7) | P2 |
| **E10** | Best validated combination | Final reported configuration | Final |

*Control note*: Keep `temperature=0.0`, `max_retries=0`, exact Unicode NFC/normalisation rules, and identical evaluation split across runs. Record model version, prompt hash, and exact CLI command for every report.

## 2. Metrics, Units & Denominators

| Metric | Unit / Denominator | Definition Notes |
| --- | --- | --- |
| **CER** | Characters / reference characters | Separate for Devanagari and Roman; report with & without diacritics |
| **WER / Word Accuracy** | Tokens / reference tokens | Exact match after documented Unicode equivalence normalisation |
| **Vowel Restoration Accuracy** | Vowel slots / ambiguous vowel slots | Evaluated on unwritten short/ambiguous vowels (not trivial explicit marks!) |
| **Izāfat P / R / F1** | Boundary slots / gold Izāfat or predicted Izāfat slots | Split into **explicit preservation**, **implicit recovery**, and **false insertion rate** |
| **Compound Boundary Accuracy** | Boundary slots / gold `COMPOUND` boundaries | Separately tracked from `IZAFAT` |
| **Atf Recognition Accuracy** | `و` slots / gold `ATF` occurrences | Ensures `shab-o-roz` isn't confused with `aur` |
| **Nuqta Preservation** | Marked consonants / gold nuqta consonants | E.g., `ख़`, `क़`, `ग़`, `ज़`, `फ़` |
| **Nasalisation Accuracy** | Nasal slots / gold nasalised slots | Distinguishes `ں` (final) vs medial `ن` |
| **Roman Diacritic Accuracy** | Diacriticised tokens / gold diacriticised tokens | Evaluates `ā, ī, ū, ñ, ḳh` against editorial spec |
| **Source-word Preservation** | Unchanged lexical items / gold tokens | Detects Hindi/English **translation** drift or hallucinated words |
| **Script Compliance** | Clean outputs / total outputs | Zero Perso-Arabic leakage into Devanagari or Roman output |
| **Cross-Script Consistency** | Consistent token pairs / total tokens | Both Devanagari and Roman map back to the **same** IR token reading |
| **Verse Structure Preservation** | Couplets with exact misra/token boundaries / total | Must remain **100%** |
| **Coverage & Abstention Rate** | Resolved (or abstained) tokens / total tokens | Report accuracy *both* over all tokens and over non-abstained tokens |
| **Latency & Cost per Sher** | ms / sher; INR ex-GST / sher | Report median/p95 latency and estimated vs actual API cost |

## 3. Edge Cases & Statistical Discipline
- **Multiple valid readings**: Accept any pronunciation listed in `accepted_alternatives[]`; do not penalise legitimate classical variants.
- **Unicode equivalence**: Normalise comparison copies (NFC, consistent nuqta composition `ख़` vs `ख+़`) without touching stored originals.
- **Repeated words & missing/inserted tokens**: Align via sequence edit distance (never naive zip!) so one extra/missing token doesn't cascade errors across the whole line.
- **Small-sample honesty (30–50 shers)**: Report raw counts (`k/n`) alongside percentages and avoid claiming statistical significance for 1–2 token differences. Use paired comparisons (e.g., McNemar / bootstrap) if running E6–E9 on a larger split.

## 4. Error Taxonomy (For M4 & M6 Analysis)
1. `VOWEL_SHORT` — wrong implicit *zabar/zer/pesh* (`janbish` vs `jumbish`)
2. `VOWEL_LONG` — `ī/e`, `ū/o/au`, hiatus loss
3. `IZAFAT_MISS` — missed implicit Izāfat
4. `IZAFAT_FALSE` — spurious Izāfat between non-Izāfat words
5. `BOUNDARY_CONFUSION` — `COMPOUND` ↔ `IZAFAT` ↔ `ATF`
6. `NUQTA_DROP` — lost nuqta (`ख` vs `ख़`)
7. `NASAL_ERROR` — missed/added `ñ` or wrong nasal assimilation
8. `ROMAN_MARKER` — missing/wrong dot marker (`vajh` vs `vaj.h`, `āīne` vs `ā.īne`)
9. `SCRIPT_LEAK` — wrong script echoed (as seen in M0 smoke test!)
10. `TRANSLATION_DRIFT` / `HALLUCINATION` — replaced Urdu word or invented token
11. `TRUNCATION_SCHEMA` — malformed JSON or `finish_reason="length"`

> **Aspirational targets (NOT measured claims)**: Izāfat F1 ≥ 0.90, vowel accuracy ≥ 95%, word accuracy ≥ 95%, compound boundary accuracy ≥ 95%, verse preservation = 100%.
