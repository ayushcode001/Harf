# 08 — HarfBench Dataset & Annotation Design

*No dataset downloaded or scraped during M1. Human verification belongs exclusively to the project owner or qualified Urdu reviewers — never label LLM output as gold ground truth.*

## 1. Size & Split Targets
- **Hackathon MVP target**: **30–50 carefully human-reviewed couplets** (~15–20 dev, ~20–30 held-out test, **strictly split by poem**).
- **Stretch goal**: 100–200 reviewed couplets if time and quality permit.
- **`data/fixtures/dev_sher.json`**: Permanent development reference only — **never** included in held-out benchmark counts.

## 2. Phenomenon Coverage Checklist
Every phenomenon below should appear across both dev and test splits (with negative examples!):
- Simple conversational vocabulary (sanity baseline)
- Explicit Izāfat (with written *zer* / *hamza*)
- Implicit Izāfat (noun-noun and noun-adjective)
- Nested Izāfat & mixed compound + Izāfat chains (like `خوں شدن دل`)
- Persian compounds & classical Persian vocabulary
- Arabic-origin words (including `ال` definite article cases)
- Ambiguous short vowels / homographs
- Nasalisation (`ں` word-final and medial `ن`)
- Nuqta-dependent distinctions (`خ, ق, غ, ز, ف`)
- Hamza & vowel hiatus; Tashdid (gemination)
- Waw-e-Atf (`شب و روز`) vs ordinary conjunction `و`
- Classical poetic contractions & expansions
- **Negative Izāfat examples** (adjacent nouns/adjectives in Hindi/Urdu syntax that must stay `SPACE`)
- Metrically ambiguous readings (for optional P2 `E8`)
- Unknown/rare OOV vocabulary

## 3. Proposed JSONL Record Schema
```json
{
  "id": "hb_0001",
  "poet": "Example Poet",
  "work": "Poem / Ghazal ID (used for poem-level splitting)",
  "source_ref": "Citation / edition details",
  "permission_status": "public_domain | cleared | private_eval_only",
  "split": "dev | test",
  "input_urdu": "misra 1\nmisra 2",
  "reference_devanagari": "verified Devanagari line 1\nverified Devanagari line 2",
  "reference_roman": "verified Roman line 1\nverified Roman line 2",
  "accepted_alternatives": [],
  "token_boundaries": [
    {"after_token_index": 3, "type": "COMPOUND"},
    {"after_token_index": 4, "type": "IZAFAT"}
  ],
  "phenomena": ["implicit_izafat", "compound_hyphen", "nuqta"],
  "verified_bahr": null,
  "annotation_status": "draft | reviewed",
  "reviewer_status": "human_verified | pending_human_review",
  "reviewer_notes": ""
}
```

## 4. Leakage Prevention & Licensing Controls
1. **Split by poem ID** (`work`), never by individual couplet or line, so refrain (*radif*) and rhyme (*qafiya*) patterns do not leak across dev and test.
2. **Near-duplicate check**: compute normalised token n-gram overlap / edit similarity across dev vs test before freezing splits.
3. **Copyright discipline**: prioritise classical **public-domain** poets (e.g., Ghalib, Mir, Dagh, Iqbal — verify edition/copyright of *any* modern digital transcription separately!). Do **not** scrape Rekhta or redistribute protected modern editions; mark non-redistributable texts `private_eval_only` and keep them outside Git (`data/private/`).
4. **Provenance**: record `reviewer_status` honestly; exclude any `pending_human_review` entry from official headline scores.
