# M5 Hybrid Engine Results (Exploratory Development Only)

> **Warning**: All results below come from the public development fixture [dev_sher.json](../data/fixtures/dev_sher.json), 16 original probes (`evaluation/experiments/dev_probes.json`), and 12 original Prism boundary cases. They are **NOT** blind held-out benchmark scores.

## 1. Lexicon Expansion (L1 → L1+L2 SQLite Store)
- L2 source: **`qmmughal/urdu-open-lexicon`** (`CC BY-SA 4.0`, pinned `e5aa30a90211fdb46e4ed7145e5a12215b1eedb2`, `3.42 MB` raw parquets in gitignored `data/raw/`).
- Total SQLite readings (`local_cache/lexicon.sqlite3`): **`8,623`** (`97` L1 curated seed + `8,526` validated L2: `8,263` `lexicon` + `263` `transliteration`).
- Rejected noise: `31,579` inflections without Devanagari, `9` script-contaminated Devanagari rows, `28` empty pronunciations, `9,005` duplicates, `2,707` multiword phrases.

| Corpus | L1 Token Cov. | L1+L2 Token Cov. | L1 Unique Cov. | L1+L2 Unique Cov. | Unknown (tok/uniq) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `dev_sher.json` *(dev seed)* | `100.00%` (17/17) | `100.00%` (17/17) | `100.00%` | `100.00%` | `0 / 0` |
| `dev_probes.json` (16 probes) | `80.85%` (38/47) | **`91.49%` (43/47)** | `75.68%` | **`89.19%`** | `4 / 4` |
| **Private `Harf_Reference`** *(aggregate)* | `33.85%` (328/969) | **`71.52%` (693/969)** | `10.88%` (52/478) | **`55.86%` (267/478)** | **`276 / 211`** |

*Usable pronunciation coverage equals surface coverage (`100%` of covered entries contain usable pronunciation data).*

## 2. H0–H4 Actual Output on `dev_sher.json`
Expected reference (never shown in prompts):
- Devanagari: `क्या वजह कहें ख़ूँ-शुदन-ए-दिल की पियारे` / `देखो तो हो आईने में तुम जुम्बिश-ए-लब को`
- Roman: `kyā vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre` / `dekho to ho ā.īne meñ tum jumbish-e-lab ko`

| Method | Model / Mode | Status | Devanagari Output | Roman Output | Latency / Cost |
| --- | --- | :---: | --- | --- | ---: |
| **H0** | Offline L1+L2 | `complete` | `क्या वजह कहें ख़ूँ-शुदन दिल की पियारे` / `देखो तो हो आईने में तुम जुम्बिश लब को` | `kyā vaj.h kaheñ ḳhūñ-shudan dil kī piyāre` / `dekho to ho ā.īne meñ tum jumbish lab ko` | `6.48 ms` · `₹0` |
| **H1** | `sarvam-105b` compact | `partial` (`invalid_b_length:17!=15`) | `कीअ वजह कहें ख़ोँ-शुदन दिल की पीअरे` / `देखो तो हो आईने मीँ तुम जुम्बिश लब को` | `kīa ojh kaheñ ḳhoñ-shudan dil kī pīare` / `dekho to ho ā.īne mīñ tum jumbish lab ko` | `2513.13 ms` · `₹0.009160` |
| **H2** | `deepseekv4.1-flash-1017` compact | `complete` | `क्या वजह कहें ख़ूँ-शुदन दिल की पियारे` / `देखो तो हो आईने में तुम जुम्बिश लब को` | `kyā vaj.h kaheñ ḳhūñ-shudan dil kī piyāre` / `dekho to ho ā.īne meñ tum jumbish lab ko` | `788.05 ms` · `₹0.014642` |
| **H3** | H2 + conditional Prism | `complete` | *(same as H2; Prism not triggered — `0` `I`/`U`)* | *(same as H2)* | `807.32 ms` · `₹0.014642` |
| **H4** | H2 + L3 unknown fallback | `complete` | *(same as H2; 0 OOV in `dev_sher`)* | *(same as H2)* | — |

## 3. 16 Original Probes Comparison (`H0`–`H4`)

| Exp | Complete / Partial | Valid Compact | Unresolved Tok | Script Leak | Calls | In / Out Tokens | Cost (INR) | Avg / Med Latency |
| --- | :---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **H0** | `13 / 3` | `16/16 (100%)` | 4 | 0 | 0 | `0 / 0` | `₹0.000000` | `0.68 / 0.70 ms` |
| **H1** (`105b`) | `11 / 5` | `13/16 (81.25%)` | 13 | 0 | 16 | `4,157 / 373` | `₹0.025935` | `930.36 / 681.32 ms` |
| **H2** (`deepseek`) | `13 / 3` | **`16/16 (100%)`** | 4 | 0 | 16 | `5,883 / 284` | `₹0.097982` | `910.69 / 784.54 ms` |
| **H3** (`+prism`) | `13 / 3` | **`16/16 (100%)`** | 4 | 0 | 17 | `6,007 / 284` | `₹0.098478` | `645.81 / 641.05 ms` |
| **H4** (`+L3`) | **`16 / 0`** | **`16/16 (100%)`** | **`0`** | **`0`** | 19 | `6,732 / 409` | `₹0.116743` | `796.50 / 641.80 ms` |

## 4. `sarvam-prism` 12-Case Boundary & Order-Sensitivity Test
- **Forward order correct**: **`7/12`**
- **Reversed order correct**: **`7/12`**
- **Option-order agreement**: **`12/12 (100%)`** — zero positional bias observed!
- **Per-class breakdown**: `ATF`: **`3/3`** (`0.89–0.93` conf), `IZAFAT`: **`2/3`** (missed `خاک وطن`), `SPACE`: **`2/3`** (false-positive `IZAFAT` on `غم کی شام` at `0.745` conf), `COMPOUND`: **`0/3`** (all predicted `SPACE`).
- **Decision**: Keep `sarvam-prism` **disabled in the default `hybrid` path** and retain it as experimental `hybrid_prism`.

## 5. Total M5 API Expenditure (`local_cache/m5_experiments/ledger.jsonl`)
- **Total live calls**: `92` (`17`×`105b`, `34`×`deepseek`, `17`×`hybrid_prism`, `24`×`prism` fwd/rev)
- **Total tokens**: `28,726` input / `1,682` output
- **M5 estimated spend**: **`₹0.404352` ex-GST** (1.6% of ₹25.00 ceiling!)
- **Cumulative M0–M5 estimated spend**: **`₹1.132630` ex-GST** (~**1,098.87 / 1,100 credits** remaining before GST/reconciliation)
