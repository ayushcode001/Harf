# M6 Error Analysis & Remaining Limitations

All observations below come directly from verified M6 outputs in `local_cache/m6_experiments/m6_summary.json` and `local_cache/lexicon.sqlite3`. No private verses are quoted.

## 1. Remaining Linguistic & Lexical Errors

| Source | Case | Observed | Expected / Issue | Root Cause |
| --- | --- | --- | --- | --- |
| `dev_probes` `R4` | `P08` (`علم بلند ہوا`) | `ilm baland huā` | `alam baland huā` (banner/flag raised) | Homograph selection error in compact `r`/`b` selector (defaulted to more common `ilm`). |
| `dev_probes` `R4` | `P12` (`خاک اور خون`) | `ḳhāk aur xūn` (`ख़ाक और ख़ून`) | `ḳhāk aur ḳhūn` | Raw L2 entry from `qmmughal/urdu-open-lexicon:lexicon` stores IPA-style `xūn` instead of Harf's provisional `ḳhūn` (Devanagari `ख़ून` is correct). |
| `dev_sher` `R3` / `R4` | `m6_compact_rb_grammar_v1` | `kyā-e-vaj.h` / `tum-e-jumbish-lab` | Plain space | Abstract `r`/`b` code prompting with grammar text still over-inserts Izāfat; `R3` vs `R4` differed on `kyā vaj.h` and `jumbish-e-lab` due to API nondeterminism (`mwe_matches_count=0`). |
| Contrastive `DS` `rot_0` | `B11` (`خوں شدن` in `خوں شدن دل`) | `SPACE` | `COMPOUND` | Model treated compound verb stem `خوں شدن` without curated compound hint as plain space. |
| Contrastive `DS` `rot_0` | `B13` (`دل شاد`) | `IZAFAT` | `COMPOUND` | Model confused adjective compound with Izāfat (`B13` and `B16` also failed in `rot_1`). |
| Contrastive `DS` `rot_0` | `B16` (`شب بیدار`) | `SPACE` | `COMPOUND` | Same compound-boundary weakness (no hyphen). |
| Contrastive `DS` `rot_1` | `B12` (`شدن دل` in `خوں شدن دل`) | `SPACE` | `IZAFAT` | Flipped from `IZAFAT` (`rot_0`) to `SPACE` (`rot_1`) when `A/B/C` option labels rotated. |
| Contrastive `105b` | `rot_0` vs `rot_1` | `16/32` vs `21/32` | Low stability | Significant option-order sensitivity (`24/32` agreement across rotations) and weak `COMPOUND` (`0/6`, `2/6`) / `IZAFAT` (`4/13`, `7/13`) recall. |
| `sarvam-prism` 32-case | `B05`, `B07` | `SPACE` | `IZAFAT` | Missed implicit Izāfat on `خاک وطن` and `آواز خلق`. |
| `sarvam-prism` 32-case | `B11`, `B13`–`B17` | `IZAFAT`/`SPACE` | `COMPOUND` | **`0/6` compound accuracy** (consistent with M5 `0/3`). |
| `sarvam-prism` 32-case | `B23`, `B24`, `B29` | `IZAFAT` | `SPACE` | False positives right before/after Hindi/Urdu postpositions (`غم کی`, `کی شام`, `محبت کا`). |

## 2. Structural & Evaluation Caveats
- **Still zero human-verified private gold couplets**: `data/private/harfbench/derived/harfbench_raw.json` awaits owner review (`S07-C01-L1` `mary` remains flagged).
- **L2 quality gap**: `211` private tokens (`180` unique) remain unknown in the `13,811`-reading store (`39` additional tokens reachable via lemma-backed morphology hints only).
- **Provisional `x` → `ḳh` gap in L2**: Wiktionary/Kaikki Romanisation is not uniform across all 13,811 entries; a targeted contextual Romanisation audit (never blind global replacement) is recommended.
- **Cross-script consistency is structural only**: `validate_cross_script_consistency()` catches mismatched `-ए-`/`-e-`, `-ओ-`/`-o-`, and script leakage, **not** shared pronunciation errors like `P08` (`ilm`/`इल्म`).
