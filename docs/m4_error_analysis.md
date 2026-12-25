# M4 Error Analysis & Architecture Implications

Classified using HarfBench `E01`–`E20` taxonomy ([error_taxonomy.md](error_taxonomy.md)).

## 1. Dominant Failure Modes Observed

| Failure Mode | Observed In | Taxonomy | Root Cause | M5 Fix |
| --- | --- | :---: | --- | --- |
| **Multi-script leakage** (`Perso-Arabic` + Bengali `আয়` inside Devanagari field!) | `sarvam-105b` E2 | `E13` | Raw LLM target-script generation | Never let LLM output final Devanagari directly; render deterministically from IR / validated vocalisation or strongly check with `deepseekv4.1-flash-1017` |
| **Nested JSON truncation (`30/64` calls)** | `sarvam-105b` E3a/E3b | `TRUNCATION` | Verbose nested `tokens[] + boundaries[]` `json_schema` causes looping/truncation on `sarvam-105b` | Use **flat/minimal schema** or per-token/compact line-level output + test `deepseekv4.1-flash-1017` on E3! |
| **Wrong short vowel** (`जनबश` / `janbash` instead of `जुम्बिश` / `jumbish`) | `sarvam-105b` E2 | `E02` | Missing lexical prior | Inject verified open-lexicon candidates (`qmmughal/urdu-open-lexicon`) |
| **Missing implicit Izāfat** (`शुदन دل`, `जनबश लब`, E1 missing both) | E0, E1, `sarvam-105b` E2, TF partial (`शुदन दिल`) | `E05` | No dedicated boundary classifier | Use **`sarvam-prism`** (`~75 ms`, `₹0.0005/call`, **3/4 zero-shot**) for every ambiguous boundary slot |
| **Compound vs Space** (`دل شاد` → `SPACE` by Prism; `ḳhūñ-shudan` hyphen dropped by TF) | Prism `P03`, TF `dev_sher` | `E07` | Subtle Persian/compound distinction without lexicon | Combine curated compound dictionary + etymology features before Prism |
| **Missing Roman diacritics / dots** (`kya`, `wajah`, `kahin`, `mein`, `pyāre`) | `sarvam-105b` E2; partial TF (`vajah`, `pyāre`) | `E12` | Prompted Roman spelling drift | Deterministic Roman renderer from single shared IR |
| **Lexicon OOV gap (`641/969` private tokens unknown)** | E1 | `E18` | 82-word seed is far too small | Ingest `qmmughal/urdu-open-lexicon` (`CC BY-SA 4.0`) |

## 2. Recommended M5 Hybrid Architecture (Evidence-Backed!)
1. **Stage 1 — Real open lexicon (`qmmughal/urdu-open-lexicon` + seed + compounds)**: dramatically cuts OOV from 66% to low single digits, supplies homograph candidates & etymology.
2. **Stage 2 — Contextual disambiguation (`deepseekv4.1-flash-1017` via Token Factory, NOT raw `sarvam-105b` nested schema!)**: zero warnings, zero script leakage, 854 ms on full sher, `₹0.011`/sher; use `sarvam-105b` only with flat schema or as cross-check when useful.
3. **Stage 3 — Per-boundary classification (`sarvam-prism`)**: invoke `POST /v2/systemone` on adjacent non-explicit token pairs (`IZAFAT` / `COMPOUND` / `ATF` / `SPACE`) — ~75 ms and ₹0.0005/call!
4. **Stage 4 — Deterministic shared IR & dual-script renderers**: zero script leakage, 100% cross-script consistency, preserves `vaj.h`, `ā.īne`, `ḳhūñ`, nuqta, takhallus quotes, and `UNRESOLVED` alternatives!
