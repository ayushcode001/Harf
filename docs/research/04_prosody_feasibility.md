# 04 — Computational Prosody Feasibility (`Ilm-e-Arooz`)

*Status: P2 experimental research direction. Never treat metrical compatibility as proof of linguistic correctness, and never force a poet's words to fit a guessed metre.*

## 1. Why Prosody Helps — and Where It Cannot

Classical Urdu ghazals follow quantitative metres (*bahr*) defined by sequences of **short (`=`, *laghu*/1 mora)** and **long (`-`, *guru*/2 morae)** syllables (plus flexible *do-chashmi* / word-final vowel shortening and permissible *zihaaf* variations).

### What Metre Can Disambiguate (RQ3)
1. **Implicit Izāfat**: Adding an Izāfat (`-e-`) adds **one short syllable (`=`)** to the line's scansion. If a candidate *without* Izāfat is 1 short syllable short of the *bahr*, and *with* Izāfat matches exactly, prosody provides strong independent evidence.
2. **Waw-e-Atf (`-o-`)**: Behaves as a short/long connector in prosody distinct from full lexical `و`.
3. **Poetic contractions/expansions**: Distinguishes monosyllabic vs disyllabic readings (e.g., `pyār` vs `piyār`).
4. **Cross-misra & ghazal-level constraints (RQ7)**: Both misras of a sher (and every sher of a ghazal) share the same *bahr*. Multi-couplet consensus sharply lowers false *bahr* guesses.

### What Metre Cannot Disambiguate (RQ9)
- **Qualitatively different short vowels**: *zabar* (`a`), *zer* (`i`), and *pesh* (`u`) all yield the **same** short syllable weight (`=`). Metre cannot distinguish `janbish` from `jumbish`!
- **Nuqta contrasts** (`क`/`क़`, `ख`/`ख़`, `ज`/`ज़`).
- **Free verse (*nazm-e-āzād*) or non-classical forms** outside supported *bahr* inventories.
- **Over-long / flexible syllables** where legitimate poetic license allows two valid weights.

## 2. Operating Modes Comparison

| Mode | Input | Reliability | Hackathon Feasibility |
| --- | --- | --- | --- |
| **Mode A — User supplies *bahr*** | Explicit *bahr* pattern + candidate readings | Highest (no circularity) | **Feasible as P2 experiment** |
| **Mode B — Isolated sher *bahr* proposal** | Single couplet → rank top compatible *bahr* patterns | Moderate (short lines match multiple metres; circular risk if used blindly) | Possible experimental ranking signal only |
| **Mode C — Ghazal-level shared *bahr*** | ≥ 3 couplets → vote/intersect compatible *bahr*s | High (false matches collapse quickly across lines) | Best long-term mode; P2/future if multi-sher UI ready |

## 3. Avoiding Circular Reasoning & False Rejections
- **Soft evidence, never a hard override**: Score metrical compatibility as `S_metre` (bounded bonus/tie-breaker) rather than deleting lexically valid readings.
- **Allow flexible syllable lattices**: Represent ambiguous syllables (e.g., word-final long vowels, *noon ghunna*) as accepting either weight during scansion rather than single fixed weights.
- **Explicit abstention**: If no known *bahr* matches within tolerance, emit `metre_status = "unknown"` and skip `S_metre`.
- **Rhyme (*qafiya*/*radif*)**: Useful only at line ends across multiple couplets (Mode C); low payoff for single-sher MVP.

## 4. Open-Source Implementation & Licence Check
- `sayedzeeshan/Aruuz` (C#, **GPL-2.0**) and `tariquesani/aruuz-nigar` (Python, **GPL-3.0**) confirm computational *taqti* is completely practical in pure Python without GPUs.
- **Licence caution**: Because `aruuz-nigar` is **GPL-3.0**, do **not** vendor or copy its code into Harf without committing the repo to GPL-3.0. For an optional P2 experiment (`E8`), implement a tiny, clean-room pattern matcher over ~10–15 common *bahr* templates (e.g., *Hazaj*, *Ramal*, *Mutaqarib*, *Mujtass*) using syllable-weight strings emitted by Harf's IR.

## 5. Minimum Viable Prosody Experiment (P2 / E8)
1. Given Mode A (known *bahr* in HarfBench metadata) + candidate lattice from E5, compute syllable-weight match score for each candidate boundary/vowel choice that alters syllable count (primarily `SPACE` vs `IZAFAT` and contractions).
2. Measure delta in **implicit Izāfat F1** and **false rejection rate** vs E5 on verified couplets.
3. Keep prosody only if it improves accuracy without hurting non-metrical lines.
