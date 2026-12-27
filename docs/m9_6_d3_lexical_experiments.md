# M9.6-D3 — Isolated Lexical Coverage, Oracle Recall & Morphology Experiments

> **Privacy & Isolation**: All experiments ran inside temporary **in-memory** SQLite clones (`:memory:`). Production `local_cache/lexicon.sqlite3` was never modified. Evaluated on `example_bank` structurally aligned `1:1` tokens only (**`9,700` scored**, **`571` unscorable**). **API spend: `₹0.00`.**

## 1. Controlled Offline Experiments (`exp_l0`–`exp_l4`)

| Condition | Lex / Usable Tokens | Usable % | Roman Exact (pre) | Roman Canon (pre/post) | Deva (pre/post) | Both Canon (pre/post) | Mean Cands | Pruned / Loss | Time (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`exp_l0_frozen`** | `7,845` / `7,845` | `80.88%` | `6,767` | `6,770` (`69.79%`) | `7,193` (`74.15%`) | **`6,473` (`66.73%`)** | `1.29` | `0` / `0` | `3,176` |
| **`exp_l1_recover_deva`** *(materialise `5,773` empty Deva)* | `7,845` / `7,845` | `80.88%` | `6,767` | `6,770` (`69.79%`) | `7,193` (`74.15%`) | `6,473` (`66.73%`) | `1.26` | `0` / `0` | `3,418` |
| **`exp_l2_safe_morph`** *(+ lemma-backed morph fallback)* | `7,845` / `8,211` | **`84.65%`** | `6,883` | `6,886` (`70.99%`) | `7,348` (`75.75%`) | **`6,581` (`67.85%`)** | `1.30` | `0` / `0` | `3,145` |
| **`exp_l3_provisional_overlay`** *(+24 readings, **IN-SAMPLE**)* | `8,162` / `8,569` | `88.34%` | `7,227` | `7,230` (`74.54%`) | `7,693` (`79.31%`) | `6,925` (`71.39%`) | `1.34` | `0` / `0` | `2,867` |
| **`exp_l4_dedupe_unpruned`** *(+ `max=10`, canon dedupe, **IN-SAMPLE**)* | `8,162` / `8,569` | `88.34%` | `7,227` | `7,230` (`74.54%`) | `7,693` (`79.31%`) | `6,925` (`71.39%`) | **`1.23`** | `0` / `0` | `2,921` |

### Key Experimental Findings
1. **Materialising empty Tier B Devanagari (`exp_l1`) produces ZERO recall gain** over runtime rendering (`6,473 → 6,473`, exact same `80.88%` usable tokens) — confirming `renderers.py` already recovers them at runtime!
2. **Pruning loss is literally `0` across all `9,700` scored tokens** (`pruned_tokens = 0`, `median_correct_rank = 1`!). Pruning at `max_candidates=5` is NOT dropping correct candidates on `example_bank`.
3. **Safe lemma-backed morphology (`exp_l2`) yields a clean, generalisable `+3.77` pts usable coverage (`+1.12` pts both-script oracle recall)** — **without** any in-sample overlay or extra API cost!
4. **`exp_l3` / `exp_l4`** (`+24` provisional `Harf71.xlsx` readings) are **IN-SAMPLE estimates only** (cannot claim generalisation); canonicalised Roman deduplication (`exp_l4`) cuts mean candidates/token `1.34 → 1.23` (`-8.2%`) with zero recall loss.

## 2. Morphological Pattern Inventory (`example_bank`)

| Pattern | Count | Notes |
| --- | ---: | --- |
| Nasal endings (`یں` / `وں`) | `1,135` | High leverage for lemma-backed `plural_en` / `oblique_plural_on` |
| Imperfective endings (`تا` / `تی` / `تے`) | `359` | Standard verb paradigm |
| Infinitive (`نا`) | `169` | Standard citation form |
| Future markers (`گے`: `60`, `گی`: `14`, `گا`: `13`) | `87` | **ALL `87 / 87` (`100%`) align `2:1`** against joined Roman/Deva forms! |
| Persian/Arabic plurals (`ان` / `ات`) | `68` | Moderate frequency |
| Standalone `گر` (`gar` / `gir`) vs agentive `-گر` suffix | `11` / `1` | Represent agentive `-گر` as suffix rule, standalone `گر` as 2-candidate L1 homograph (`gar`/`gir`) |
| Persian plural `ہائے` | `0` in `example_bank` | Covered by existing M8 rule |

**Recommended representation for future markers (`گا`/`گی`/`گے`)**: Keep immutable original Urdu tokens intact (`ہو گا` = 2 source tokens); represent `گا`/`گی`/`گے` as **independent lexical/suffix entries** (`gā`/`gī`/`ge`, `गा`/`गी`/`गे`) and handle joined display (if ever desired) strictly at the **boundary rendering layer** without destructively merging source tokens.
