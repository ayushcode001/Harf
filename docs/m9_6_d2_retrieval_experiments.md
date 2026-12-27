# M9.6-D2 — Grammatical Similarity Retrieval & Example-Bank Discovery

> **Important Distinction**: **Retrieval coverage ≠ linguistic accuracy.** All metrics below measure leave-one-poem-out retrieval coverage, label balance, diversity, feature alignment, and leakage safety over the **`22` provisional boundary examples** (`11` `IZAFAT`, `11` `SPACE`, `11` distinct heads) inside `example_bank`. **API spend: `₹0.00` (100% offline).**

## 1. Implementation

Added evaluation-only module `evaluation/grammatical_retrieval.py` + offline runner `scripts/analyze_m9_6_d2.py` + `7` synthetic unit tests in `evaluation/tests/test_grammatical_retrieval.py`.

Strict leakage guards (identical across all modes — **never weakened**):
- Same `poem_id` excluded.
- Same exact/near-duplicate poem cluster excluded (`poem_clusters`).
- Restricted to `allowed_poems = example_bank` only.
- `api_permitted is False` and `human in ("Pending", "Accept")`.
- Near-copy local window rejection (`SequenceMatcher` ratio ≥ `0.90`).
- Round-robin balanced label selection (`IZAFAT` + `SPACE`); abstains (`[]`) if fewer than `2` labels remain.
- `max_per_head = 1` prevents one head from dominating few-shot slots.

Interpretable grammatical features extracted from **raw NFC context** (preserving explicit Urdu diacritics before lookup normalisation):
- Explicit orthographic cues (`has_explicit_izafat_mark`, `is_persian_plural_izafat_token`, `is_vowel_final_izafat_candidate`, ending class: `silent_he` / `vowel_final` / `noon_ghunna` / `consonant_final`).
- Local syntactic context (preceding/following postpositions, following finite auxiliary verb, adjacent standalone `و` Atf, adjacent punctuation).
- Line position bucket (`line_initial` / `line_medial` / `line_final`) and Persian compound prefix/suffix hints.
- Optional read-only `L1`/`L2` lexicon metadata: coarse POS tags (`noun`, `adj`, `verb`, `pron`, `postp`, `conj`) and etymology (`persian`, `arabic`, `indic`).

## 2. Controlled Comparison (`22` Boundary Queries, Leave-One-Poem-Out)

| Mode | Contrast Hits | Abstentions | Balanced Labels | Avg Distinct Heads / Poems | Mean Similarity | Same-Poem / Cluster Leaks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **`exact_head`** *(baseline)* | `0 / 22` (`0%`) | `22` | `0 / 22` | `0.0` / `0.0` | `0.000` | `0` / `0` |
| **`gram_no_lex`** *(surface + syntax only)* | **`22 / 22` (`100%`)** | `0` | `22 / 22` | `4.0` / `4.0` | `11.268` | `0` / `0` |
| **`gram_full`** *(+ read-only POS & etymology)* | **`22 / 22` (`100%`)** | `0` | `22 / 22` | `4.0` / `4.0` | `13.474` | `0` / `0` |

### Neighbour Grammatical-Feature Alignment (`88` Retrieved Neighbours Total)

| Mode | Explicit Mark Match | Left Ending Match | Next Postposition Match | Left POS Overlap | Left Etymology Overlap |
| --- | ---: | ---: | ---: | ---: | ---: |
| `gram_no_lex` | `88/88` (`100.0%`) | `88/88` (`100.0%`) | `84/88` (`95.5%`) | `63/88` (`71.6%`) | `40/88` (`45.5%`) |
| **`gram_full`** | `88/88` (`100.0%`) | `88/88` (`100.0%`) | `79/88` (`89.8%`) | **`72/88` (`81.8%`)** | **`64/88` (`72.7%`)** |

**Key finding**: Lexicon POS & etymology cues sharply improve **structural/etymological relevance** of retrieved examples (**`+27.3` pts etymology overlap, `+10.2` pts POS overlap**) while maintaining `100%` explicit-mark and ending-class alignment and zero poem/cluster leaks.

## 3. Automated Discovery (`example_bank` Partition Exclusively)

Discovered unreviewed, non-redundant candidates **strictly inside `example_bank`** (skipping `dev`, `held_out_eval`, `scan_04.png`, and any window already in `Harf71.xlsx`):

| Target Homograph | New `example_bank` Occurrences | Distinct Labels | Distinct Poems | Label Balance (`top` / `second`) | Status |
| --- | ---: | ---: | ---: | --- | --- |
| `میں` | `333` | `2` | `90` | `250 / 83` | Rich contrast available |
| `تو` | `164` | `2` | `81` | `144 / 20` | Rich contrast available |
| `کیا` | `80` | `2` | `40` | `77 / 3` | Minority reading scarce (`3` occ.) |
| `ہوا` | `56` | `2` | `32` | `28 / 28` | Perfectly balanced |
| `اسے` | `19` | `2` | `11` | `16 / 3` | Minority reading scarce (`3` occ.) |
| `گر` | `7` | `2` | `7` | `6 / 1` | Minority reading scarce (`1` occ.) |
| `کھلے` | `2` | **`1`** | `2` | `2 / 0` | **Contrast gap** (only 1 label observed) |
| `کھلا` | **`0`** | **`0`** | **`0`** | `0 / 0` | **Corpus scarcity gap** (none remaining) |

**Boundary discovery (`example_bank` only)**:
- **Positive Izāfat candidates**: `341` across `84` poems (`277` implicit ref, `37` explicit mark, `27` vowel-final).
- **Hard-negative Izāfat candidates** (adjacent noun/adj or Perso-Arabic pairs lacking reference Izāfat): `495` across `94` poems.
- **Deduplicated private review queue**: `data/private/harf_memory_v1/discovery_review_queue.tsv` — **`104` rows** (`54` homograph, `25` positive Izāfat, `25` hard-negative Izāfat), all pre-set `human_decision=Pending`, `api_permitted=false`, `provisional=true`.

## 4. Recommended Production Architecture (Deferred Until Owner Approval)

1. **Fix missing Tier B Devanagari first** (e.g. `khilā`/`khulā` — zero runtime cost, fixes candidate availability before changing selection!).
2. **Keep lexicon expansion strictly local & curated**: review the `23` missing forms in `Harf71.xlsx` + top unknown forms from M9.6-D1 before importing approved entries into `L1`.
3. **Use two distinct retrieval modes (only after explicit approval + `api_permitted=True` gating)**:
   - **Word homographs**: exact-head, balanced-label retrieval (`limit=2–4`), excluding query poem cluster & near-copy windows.
   - **Izāfat boundaries**: **`gram_full`** grammatical-similarity retrieval (`limit=4`, `max_per_head=1`, round-robin `IZAFAT`/`SPACE`), strictly enforcing poem-cluster & split exclusion.
4. **Hard production gate**: never allow `human="Pending"` or `api_permitted=False` records into any external Sarvam prompt. Always run a held-out accuracy ablation (dev/test accuracy, NOT just retrieval coverage!) before enabling in production.
