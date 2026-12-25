# 01 — Prior Art & Literature Review

*Scope: Focused survey of peer-reviewed papers, preprints, and open-source tools directly relevant to Harf. Access levels are labelled honestly per [09_references.md](09_references.md). Never infer full-paper claims from abstracts.*

## 1. Urdu–Hindi Machine Transliteration

| Work | Approach | Key Takeaway for Harf | Limitations |
| --- | --- | --- | --- |
| **Malik, Boitet & Bhattacharyya (COLING 2008, `C08-1068`)** | Finite-State Transducers (FSTs) with a **Universal Intermediate Transcription (UIT)** shared phonetic inventory | Validates using a single shared intermediate representation between Perso-Arabic Urdu and Devanagari rather than direct ad-hoc mapping | Rule/FST-only; does not perform contextual poetry disambiguation or implicit Izāfat recovery |
| **Bhat, Bhat, Jain & Sharma (COLING 2016, `C16-1039`)** | Statistical transliteration with sentence-level decoding and cross-register embeddings | Demonstrates that sentence-level context improves script bridging between Urdu and Hindi registers | Targets modern prose / NLP transfer rather than classical poetic pronunciation or Rekhta-style diacritics |
| **Aksharantar (Madhani et al., Findings of EMNLP 2023)** | Large-scale open Indic transliteration corpus (word pairs) and neural models | Useful OOV/informal Latin reference; shows scale of parallel word pairs needed for neural G2P | Primarily word-level informal romanisation without classical poetic diacritics or Izāfat connectors |
| **Dakshina (Roark et al., LREC 2020)** | Wikipedia text, romanisation lexicons, and sentence-level Latin↔native script parallel data | Cleanly licensed (`CC BY-SA 4.0`) modern reference for Urdu script↔informal Latin | Modern Wikipedia prose; informal ASCII Latin loses vowel length, nuqta, nasalisation, and Izāfat |

## 2. Short-Vowel Restoration & Urdu G2P

| Work | Approach | Key Takeaway for Harf | Limitations |
| --- | --- | --- | --- |
| **Ali & Hussain (2010, CLE)** | Letter-level trigram model + morphological stemmer + POS tagging + pronunciation lexicon | Classic demonstration that combining lexical priors with contextual/morphological evidence beats pure character statistics | Prose-oriented; resource availability/licensing from CLE must be checked individually |
| **Zabar Mini (Khalil, 2026, `arXiv:2612.22337`)** | Compact 159,824-param dilated CNN tagger + word-level lexical priors; preserves all base letters | Reports **93.48% letter / 87.58% exact word accuracy** on Ali & Hussain's dense test set; confirms lexical priors meaningfully lift accuracy | Offline diacritiser only — does **not** solve Izāfat/compound hyphenation, Devanagari/Roman dual rendering, or classical poetry alternatives |
| **Lafzyn (`mahwizzzz/lafzyn`, Hugging Face)** | Fine-tuned Qwen3.5-0.8B Urdu→IPA model trained on 100k pairs (`Apache-2.0`) | Evidence that neural Urdu G2P is feasible; relevant future comparison target | Large local weight download excluded under M1/hackathon rules |

## 3. Ezafe / Izāfat Detection

| Work | Approach | Key Takeaway for Harf | Limitations |
| --- | --- | --- | --- |
| **Asghari, Maleki & Faili (EACL 2014)** | Probabilistic sequence labelling for Persian Ezafe recognition | Directly supports treating **implicit Izāfat as a grammatical boundary classification task** (RQ2) | Designed for Persian prose; Urdu blends Persian Ezafe with Hindi/Prakrit syntax where adjacent nouns often take **no** connector |
| **Nourian et al. (ACL/IJCNLP 2015)** | Dependency parsing study showing explicit Ezafe handling yields substantial parsing gains | Shows Izāfat is a structural syntactic cue, not a cosmetic diacritic | Persian parsing focus; requires adaptation for Urdu-only syntactic environments |
| **Columbia Urdu Izafat Handout** (`columbia.edu/~mk2580/.../izafat.pdf`) | Pedagogical grammar specification | Authoritative reference for explicit/implicit Izāfat rules in Urdu teaching | Unverified full PDF contents in this session (listed as lead) |

## 4. Computational Urdu Prosody

| Tool / Project | Stack & Licence | Capabilities | Caveats for Harf |
| --- | --- | --- | --- |
| **Aruuz (`sayedzeeshan/Aruuz`)** | C#, **GPL-2.0** | Foundational digital scansion (*taqti*) and *bahr* matcher | GPL-2.0 copyleft; desktop/library architecture |
| **Aruuz-Nigar (`tariquesani/aruuz-nigar`)** | Python port/extension, **GPL-3.0** | *Taqti*, *bahr* matching, *qafiya*/*radif*, Flask UI, MCP server | **GPL-3.0 copyleft** prohibits casual copying into non-GPL code; treat as algorithmic reference unless adopting GPL-3.0 |
| **UrduBahr (`urdubahr.com`)** | Web service | Online scansion reference | Internal implementation unverified; cannot depend on external web scraping |

## 5. Key Synthesis & Research Gap

No verified single system discovered in this review combines:
1. Context-aware **implicit Izāfat vs. compound hyphen vs. plain space** classification for **Urdu poetry**,
2. **Short-vowel restoration** grounded in curated lexical candidates,
3. A **single shared source-aligned linguistic representation** guaranteeing deterministic cross-script consistency between **Devanagari** and **diacritic-preserving Roman Urdu**, and
4. **Explicit ambiguity/alternative reporting** rather than silent hallucination.

Note on M0 observation: `sarvam-105b` raw prompting (`جنبش لب`) recognised Izāfat but mixed Nastaliq into the Devanagari field and emitted `janbish` instead of `jumbish` — empirically illustrating why raw end-to-end LLM prompting is insufficient without lexical grounding and deterministic rendering.
