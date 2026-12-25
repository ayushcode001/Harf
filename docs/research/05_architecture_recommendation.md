# 05 — Recommended Architecture, IR & Mathematical Design

*Status: M1 engineering recommendation. Schema and engine code will be implemented during M2 and M5.*

## 1. Recommended MVP Hybrid Pipeline

```text
Raw Urdu input (unmodified UTF-8, logical order)
    ↓
1. Lossless Unicode normalisation & source-offset alignment (preserve U+0650, U+0654, U+06C2, U+06BA, newlines)
    ↓
2. Tokenisation & sher/misra segmentation (preserve exact line & boundary slots)
    ↓
3. Lexical candidate generation (compact verified lexicon + explicit diacritic checks)
    ↓
4. Contextual model inference (Sarvam 105B with JSON Schema output + reasoning_effort tuned)
    ↓
5. Structural & linguistic validation (schema, token-count match, script purity, explicit-mark preservation)
    ↓
6. Ambiguity detection & conditional escalation (Prism* / Token Factory fallback ONLY on flagged spans)
    ↓
7. Shared source-aligned pronunciation IR (single source of truth)
    ↓
8. Deterministic Devanagari renderer  +  Deterministic Roman Urdu renderer
    ↓
9. Output consistency check & uncertainty reporting
```
*\*Prism step enabled only after M4 empirically verifies Urdu capability.*

## 2. Intermediate Representation (IR) Comparison

| Candidate IR | Pros | Cons | Fit |
| --- | --- | --- | :---: |
| A. Fully vocalised Urdu | Compact, native script | Still loses Roman dot/hiatus (`vaj.h`), compound vs Izāfat hyphen, and multi-reading metadata | Partial |
| B. Pure IPA | Standard, phonetically precise | Loses orthographic/editorial distinctions needed for Rekhta-inspired Romanisation (e.g., `ā.īne` vs `āīne`, nuqta origin) | Partial |
| C. X-SAMPA / CISAMPA | ASCII-safe, matches CLE inventory | Unfriendly for debugging & LLM JSON generation; still loses boundary/editorial info | Low |
| D. Custom phoneme inventory | Exact control over Urdu contrasts | Needs custom mapping tables to/from lexicons & LLMs | Medium |
| E. Structured source-aligned tokens | Keeps raw surface, offsets, candidates, uncertainty, provenance | Needs orthographic/phonemic payload per token | Good |
| **F. Combined structured token + phonemic/orthographic representation (Recommended)** | Preserves **every** requirement: raw Urdu offsets, vowels, nasalisation, nuqta, separate boundary class, alternatives, prosody weights, and deterministic dual-script rendering | Slightly larger JSON schema (mitigated by keeping MVP fields lean) | **Best** |

### Separate Boundary Class (Never Embedded Inside Tokens)
Each gap between adjacent tokens carries an explicit enum:
- `SPACE` — ordinary word break
- `COMPOUND` — compound hyphen (`خوں-شدن` → `ḳhūñ-shudan` / `ख़ूँ-शुदन`)
- `IZAFAT` — Izāfat connector (`جنبش لب` → `जुम्बिश-ए-लब` / `jumbish-e-lab`)
- `ATF` — Waw-e-Atf construction (`شب و روز` → `शब-ओ-रोज़` / `shab-o-roz`)
- `UNRESOLVED` — ambiguous boundary surfaced for user/human review

### Minimal MVP Token Fields (Planned for M2)
`token_id`, `sher_id`, `misra_id`, `raw_surface`, `char_span`, `normalised_lookup`, `selected_reading` (phoneme/segment list preserving nuqta, gemination, nasalisation, hiatus), `candidates[]`, `orthographic_evidence`, `boundary_after` (enum above), `decision_source` (`explicit_mark` | `lexicon` | `rule` | `sarvam-105b` | `prism` | `token_factory` | `human`), `uncertainty` (`certain` | `ambiguous` | `unresolved`), `review_status`.

## 3. Mathematical Formulation (Critical Assessment)

Proposed constrained candidate selection:
$$R^* = \arg\max_{R \in C(U)} \left( w_1 S_{\text{lexical}} + w_2 S_{\text{context}} + w_3 S_{\text{grammar}} + w_4 S_{\text{metre}} + w_5 S_{\text{rhyme}} \right)$$

**Critical assessment**:
- The formulation is **conceptually sound** for separating hard feasibility (`C(U)` — compatible with raw base letters and explicit diacritics) from soft evidence (`S_*`).
- **Warning**: Arbitrary hand-picked weights `(w1..w5)` are **not** scientifically justified, and `S_context` (LLM probabilities/selections) is not directly calibrated against `S_lexical` or `S_metre`.
- **Practical hackathon approach**:
  1. Treat explicit diacritics, base-letter compatibility, and token/line preservation as **hard constraints** (`C(U)`).
  2. Use a **transparent, interpretable decision hierarchy** in M5 (`explicit diacritics` → `unambiguous lexicon/rule` → `contextual LLM selection over constrained candidates` → `conditional verification / abstention`).
  3. Only introduce weighted scoring (`w1..w5`) once M3/M4 produce a held-out dev split sufficient to tune and normalise features without leakage.

## 4. Candidate-Selection Algorithm Comparison

Naive enumeration explodes exponentially (e.g., 15 ambiguous tokens × 3 readings = $3^{15} = 14{,}348{,}907$ sequences).

| Algorithm | Complexity | Pros | Cons | Hackathon Fit |
| --- | --- | --- | --- | :---: |
| **1. Rule-based candidate elimination** | $O(N \cdot k)$ | Zero cost, deterministic, interpretable | Cannot resolve contextual ambiguity alone | **Yes (stage 1)** |
| **2. Candidate lattice + per-span selection** | $O(N \cdot k)$ | Avoids explosion cleanly; preserves alternatives | Ignores long-range coupling unless paired with context | **Yes (MVP core)** |
| **3. Dynamic programming / Viterbi** | $O(N \cdot k^2)$ | Exact optimal decoding for local bigram/grammar transitions | Requires transition probabilities/costs we don't have in M1 | Future / M6 |
| **4. Beam search** | $O(N \cdot B \cdot k)$ | Handles global prosody scores cleanly | Slightly more code; risk of pruning valid rare readings | P2 (with *bahr*) |
| **5. Weighted FST** | Linear in input (compiled) | Gold standard (Malik 2008); blazing fast | High authoring effort for classical poetry; weak context | Too heavy for MVP |
| **6. Weighted edit distance** | $O(L_1 L_2)$ | Good for lexicon fuzzy match / evaluation metrics | Not a contextual disambiguator | Helper only |
| **7. Constraint satisfaction (CSP)** | Worst-case exponential | Crisp hard constraints | Fragile on poetic exceptions / unknown words | Partial (hard filters) |
| **8. Joint pronunciation + metre search** | $O(N \cdot B \cdot |M|)$ | Can resolve Izāfat globally | Needs *bahr* inventory & careful calibration | P2 (`E8`) |

**Recommendation**: Stage-1 deterministic hard filtering + compact per-token candidate lattice + contextual `sarvam-105b` JSON-schema selection over unresolved spans + deterministic dual-script renderers. Revisit beam search/Viterbi only if M6 error analysis shows measurable payoff.
