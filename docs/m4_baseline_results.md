# M4 Baseline Results (Exploratory Development Only)

> **Warning**: All results below are **exploratory development observations** on the public fixture [dev_sher.json](../data/fixtures/dev_sher.json) and 16 original probes (`evaluation/experiments/dev_probes.json`). They are **NOT** held-out benchmark scores and **no headline accuracy claims are made**.

## 1. Authoritative Public Dev Fixture (`dev_sher.json`)

Expected reference (never shown in prompts):
- Devanagari: `क्या वजह कहें ख़ूँ-शुदन-ए-दिल की पियारे` / `देखो तो हो आईने में तुम जुम्बिश-ए-लब को`
- Roman: `kyā vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre` / `dekho to ho ā.īne meñ tum jumbish-e-lab ko`

| Method | Model / Mode | Status | Devanagari Output | Roman Output | Warnings / Latency / Cost |
| --- | --- | :---: | --- | --- | --- |
| **E0** | Char map | `ok` | `कीअ वजह कहीँ ख़वँ शदन दल की पीअरे` / `दीखव तव हव आईीने मीँ तम जनबश लब कव` | `kīa ojh khīñ ḳhoñ shdn dl kī pīare` / `dīkho to ho āīīne mīñ tm jnbsh lb ko` | Naive char floor · `0.16 ms` · `₹0` |
| **E1** | Seed lexicon + rules | `ok` | `क्या वजह कहें ख़ूँ-शुदन दिल की पियारे` / `देखो तो हो आईने में तुम जुम्बिश लब को` | `kyā vaj.h kaheñ ḳhūñ-shudan dil kī piyāre` / `dekho to ho ā.īne meñ tum jumbish lab ko` | 4 homographs flagged · `1.05 ms` · `₹0` |
| **E2** | `sarvam-105b` (`none`) | `ok` | `کیا وجہ کہیں ख़ों शुदन دل کی प्यारे` / `देखो तो हो আয়ने में तुम जनबश लब को` | `kya wajah kahin khōn shudan dil ki pyāre` / `dēkhō to hō ā'īne mein tum janbash lab ko` | `script_leakage` (Perso-Arabic + Bengali `আয়`!) · `1038.49 ms` · `₹0.005175` |
| **E2** | `sarvam-105b` (`low`) | `ok` | `کیا وجہ کہیں خوں شدن دل کی پیارے` / `دیکھو تو ہو آئینے میں تم جنبش لب کو` | `kya wajah kahīn khũ hon dēl kī pīārē` / `dēkhō to ho āīnē mē̃ tum janbaś lab kō` | Echoed full Urdu in Deva field · `470.37 ms` · `₹0.002964` |
| **E3a** | `sarvam-105b` (`none`, no dict) | `invalid_json` | `null` | `null` | Truncated at `800` out tokens (`finish_reason=length`) · `1122.92 ms` · `₹0.029950` |
| **E3b** | `sarvam-105b` (`none`, +dict) | `invalid_json` | `null` | `null` | Truncated at `800` out tokens (`finish_reason=length`) · `1098.94 ms` · `₹0.035484` |
| **Pilot TF** | `deepseekv4.1-flash-1017` (E2) | `ok` | `क्या वजह कहें ख़ूँ शुदन दिल की प्यारे` / `देखो तो हो आईने में तुम जुंबिश-ए-लब को` | `kyā vajah kaheñ ḳhūñ shudan dil kī pyāre` / `dekho to ho ā.īne meñ tum jumbish-e-lab ko` | **0 warnings** · `854.00 ms` · `₹0.011410` |

*Note on E1 fairness*: `seed_urdu_lexicon.json` (`82` entries, `harf_seed_m4`) includes words appearing in `dev_sher.json` (`development_seed`), not hardcoded couplets; E1 therefore correctly gets `ख़ूँ-शुदन` and `जुम्बिश` from lexical lookup while missing both implicit Izāfats (`शुदन-ए-दिल`, `जुम्बिश-ए-लब`).

## 2. 16 Original Development Probes Summary (`stage2`)

| Method | Calls | OK | Warnings | In Tokens | Out Tokens | Est. Cost (INR, ex-GST) | Avg / Median Latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **E0** | 16 | 16 | 16 | 0 | 0 | ₹0.000000 | `0.04 / 0.03 ms` |
| **E1** | 16 | 16 | 17 | 0 | 0 | ₹0.000000 | `0.33 / 0.30 ms` |
| **E2** (`sarvam-105b`) | 16 | 16 | 5 | 4,077 | 652 | ₹0.022126 | `208.13 / 190.55 ms` |
| **E3a** (`sarvam-105b`) | 16 | 3 | 26 | 5,497 | 8,996 | ₹0.249918 | `952.64 / 958.64 ms` |
| **E3b** (`sarvam-105b`) | 16 | 3 | 27 | 7,448 | 8,975 | ₹0.263911 | `906.81 / 881.76 ms` |

## 3. Optional Pilots

### A. Sarvam Prism (`POST /v2/systemone`, 4 zero-shot boundary probes)
| Probe | Phrase | Expected | Prism Choice | Top Prob / Conf | Latency | Cost (INR) |
| --- | --- | :---: | :---: | :---: | ---: | ---: |
| `P01` | `جنبش لب` | `IZAFAT` | **`IZAFAT`** | `0.685 / 0.580` | `160.82 ms` | `₹0.000512` |
| `P03` | `دل شاد` | `COMPOUND` | `SPACE` | `0.730 / 0.640` | `73.81 ms` | `₹0.000496` |
| `P04` | `شب و روز` | `ATF` | **`ATF`** | `0.951 / 0.934` | `72.94 ms` | `₹0.000496` |
| `P09` | `کتاب میز پر ہے` | `SPACE` | **`SPACE`** | `0.940 / 0.920` | `79.38 ms` | `₹0.000516` |

*4/4 valid responses, 3/4 correct zero-shot — strong evidence that `sarvam-prism` handles Perso-Arabic Urdu boundaries cheaply (`~₹0.0005/call`, `~75 ms`). Too small a sample to claim calibration.*

### B. Token Factory (`deepseekv4.1-flash-1017`, E2)
- `dev_sher`: `ok`, 0 warnings (`854.00 ms`, `₹0.011410`) — nailed `जुंबिश-ए-लब` / `jumbish-e-lab` and `ḳhūñ`, `ā.īne`, `meñ`, `kaheñ`.
- `P01` (`جنبش لب`): `जुंबिश-ए-लब` / `junbish-e-lab` (`358.84 ms`, `₹0.006906`, 0 warnings).
- `P06` (`کیا ہوا`): `क्या हुआ` / `kyā huā` (`298.60 ms`, `₹0.006356`, 0 warnings — correct homograph!).

## 4. Total Live M4 Expenditure (From `local_cache/m4_experiments/ledger.jsonl`)
- **Total paid calls**: `64` (`sarvam-105b`: 57, `sarvam-prism`: 4, `deepseekv4.1-flash-1017`: 3)
- **Status breakdown**: `34 ok`, `30 invalid_json` (almost entirely `sarvam-105b` E3a/E3b nested-schema truncation)
- **Total tokens**: `24,011` input / `23,615` output / `0` reasoning reported
- **Total estimated M4 cost**: **`₹0.712871` ex-GST** (7.1% of ₹10.00 M4 ceiling)
- **Cumulative M0–M4 estimated spend**: **`₹0.728278` ex-GST** (~1,099.27 / 1,100 credits remaining before GST/reconciliation)
- **Overall latency**: avg `674.16 ms`, median `840.62 ms`
