# 02 — Datasets & Lexical Resource Inventory

*No bulk datasets were downloaded during M1. Public accessibility never implies redistribution rights. Verify every licence file directly before ingesting data in M2/M3.*

## 1. Classification Scheme
- **A**: Suitable for direct integration (clear permissive/share-alike licence, structured format).
- **B**: Suitable after transformation and licence compliance (attribution/share-alike/schema conversion).
- **C**: Reference-only (non-commercial restriction, unclear transcription terms, or copyrighted web source).
- **D**: Unavailable or technically unsuitable for Harf's core goal.
- **E**: Licence or reuse conditions unresolved.

## 2. Inventory Table

| Resource | Source | Size & Format | Pronunciation / Vowels | Licence | Class | Contribution / Caveats |
| --- | --- | --- | --- | --- | :---: | --- |
| **Urdu Open Lexicon** (`qmmughal/urdu-open-lexicon`) | Hugging Face (`qmmughal`) | ~190,548 rows; structured tabular | A'erab diacritisation, IPA G2P, transliteration, morphology | Reported **CC BY-SA 4.0** (verify repo card before ingest!) | **B** | **Top candidate** for M2 compact lexicon extraction; inspect sample quality & origin provenance (ensure no tainted scraped data) |
| **Kaikki.org Urdu Wiktionary** (`kaikki.org`) | Kaikki / Wiktionary (`wiktextract`) | Large JSONL (exact Urdu entry count unverified) | Partial IPA, etymology (Persian/Arabic/Indic), POS, spelling variants | **CC BY-SA 4.0 / GFDL** | **B** | High-trust community etymology & Persian/Arabic loanword identification (helps Izāfat eligibility!) |
| **Aksharantar (Urdu)** | AI4Bharat | Large parallel word-pair corpus | Informal Latin↔Urdu (no classical vowels/Izāfat) | Code MIT; manual/benchmarks **CC-BY 4.0**; mined **CC0** | **B** | Helpful for secondary spelling cross-checks / OOV normalisation; insufficient alone for poetic diacritics |
| **Dakshina (Urdu)** | Google Research | Wikipedia + lexicons + parallel sentences | Informal ASCII Latin↔Urdu | **CC BY-SA 4.0** | **C** | Useful frequency/modern prose reference; lacks vowel length, nuqta, nasalisation, and Izāfat |
| **Urdu G2P Phoneme Dictionary** (`humair-m/urdu-g2p-dictionary`) | Hugging Face / GitHub | 478,000+ Nastaliq→IPA mappings | Extensive IPA | **Non-Commercial Use Only** | **C** | Academic/reference cross-check only; do **not** bundle into Harf if redistribution/commercial flexibility is needed |
| **Platts Urdu Dictionary (1884)** | DSAL (`dsal.uchicago.edu/dictionaries/platts`) | Classic historical lexicon (HTML) | Rich classical vowels, Persian/Arabic roots | 1884 text public domain; **DSAL digital edition reuse terms unresolved** | **E** | Gold-standard classical spelling reference for manual lookup; **do not scrape** |
| **CLE Urdu Phonetic Inventory** | `cle.org.pk` | Phoneme table (IPA + CISAMPA) | Complete inventory (no lexicon) | Open linguistic resource (attribution to CLE/UET Lahore) | **A** | **Direct reference** to validate Harf's phoneme/grapheme inventory in M2 |
| **Lafzyn** (`mahwizzzz/lafzyn`) | Hugging Face | Qwen3.5-0.8B model (100k pairs) | Urdu→IPA | **Apache-2.0** | **D** (for hackathon) | Excluded during hackathon (local weight download prohibited; no hosted inference infra) |
| **Rekhta Dictionary / Poetry** | `rekhta.org` | Large curated literary site | Classical poetic spellings & Izāfat | **Proprietary / Copyrighted** | **C** | Strictly manual spot-check reference; **never scrape or redistribute** |
| **Aruuz-Nigar** (`tariquesani/aruuz-nigar`) | GitHub | Python scansion & bahr rules | Syllabic weights & *bahr* definitions | **GPL-3.0** | **C** (unless GPL) | Algorithmic reference only; direct import triggers GPL-3.0 copyleft |

## 3. Recommended Top 4 Realistically Usable Resources (M2)

1. **`qmmughal/urdu-open-lexicon`** *(after verifying Hugging Face card, exact licence, and small quality sample)* — primary candidate for compact vowelised/IPA lexical lookup.
2. **Kaikki.org Urdu JSONL extract** — etymology (`Persian`/`Arabic`/`Indo-Aryan`), POS tags, and partial IPA for Izāfat eligibility heuristics.
3. **CLE Urdu Phonetic Inventory (`CISAMPA` / IPA)** — canonical phoneme checklist to prevent gaps in M2's intermediate representation.
4. **Aksharantar (Urdu mined CC0 / manual CC-BY 4.0 subset)** — optional fallback word-frequency & informal Latin sanity check.

## 4. Fallback Strategy (If Open Lexicon Quality Is Uneven)

Do **not** manually transcribe thousands of words during a 5-day hackathon. Instead, construct a **compact high-value seed lexicon** (target: 500–2,000 entries for M2–M5) prioritised by:
1. **Frequency** in classical Urdu poetic vocabulary (particles, auxiliaries, postpositions: `کو`, `میں`, `کی`, `تو`, `ہو`, `کہیں`).
2. **Ambiguity** (homographs whose vowels change pronunciation/meaning, e.g., `بر`, `در`, `پر`, `مل`, `کہ`).
3. **Classical poetic & Persian/Arabic loanword relevance** (e.g., `جنبش`, `خوں`, `شدن`, `وجہ`, `آئینہ`, `چشم`, `زلف`, `بادہ`).
4. **Observed error frequency** on the development set (strictly never fitting held-out test poems!).
5. **Human review effort**: focus manual review on ambiguous/high-leverage entries; keep provenance tags (`lexicon_source`, `review_status`).
