# M9.6.2 — Controlled P0–P5 Offline Before-and-After Comparison

> **Evaluation Scope**: Constant `example_bank` partition (`9,700` scored `1:1` tokens, `571` unscorable). Offline candidate oracle recall does **not** represent live hybrid transliteration accuracy. Zero held-out poems used. Zero API spend (`₹0.00`). Reproducible runner: `scripts/run_m9_6_2_experiments.py`.

## 1. Stage-by-Stage Results

| Stage | Surface Lex | Usable Cov | Unknown | Roman Oracle (pre) | Deva Oracle (pre) | Both-Script Oracle (pre/post) | Mean Cands | Pruned Loss | Invalid | Time (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`P0` (frozen `lexicon.sqlite3`)** | `7,845/9,700` (`80.88%`) | `7,845` (`80.88%`) | `1,855` | `6,770` (`69.79%`) | `7,255` (`74.79%`) | `6,501` (`67.02%`) | `1.29` | `0` | `0` | `3,202` |
| **`P1`+`P2` (new DB + renderer)** | `7,830/9,700` (`80.72%`) | `7,830` (`80.72%`) | `1,870` | `6,780` (`69.90%`) | `7,240` (`74.64%`) | **`6,512` (`67.13%`)** | `1.28` | `0` | `0` | `2,988` |
| **`P3` (+ safe morph flag)** | `7,830/9,700` (`80.72%`) | **`8,201` (`84.55%`)** | **`1,499`** | **`6,898` (`71.11%`)** | **`7,406` (`76.35%`)** | **`6,624` (`68.29%`)** | `1.33` | `0` | `0` | `3,635` |
| **`P4` (context-safe cache)** | — | — | — | — | — | — | — | `0` | `0` | **`0` collisions** |
| **`P5` (+ canon Roman dedupe)** | `7,830/9,700` (`80.72%`) | **`8,201` (`84.55%`)** | **`1,499`** | **`6,898` (`71.11%`)** | **`7,406` (`76.35%`)** | **`6,624` (`68.29%`)** | **`1.22`** | `0` | `0` | `4,362` |

*(Note: The `-15` token dip in `surface_lex_cov` from `P0` → `P1`/`P2` comes from quarantining `43` non-word `pos='character'` rows to Tier C, while **both-script oracle recall still improved `+11` tokens** in `P1`/`P2` and **`+123` tokens (`+1.27` pts)** in `P3`/`P5`! `median_rank = 1.0` across every stage.)*

## 2. All 15 Diagnostic Forms — Before vs. After

| Word | Before (`P0`) | After (`P5` / replacement DB) | Status |
| --- | --- | --- | --- |
| `کھلا` | `khulā`/`खुला`, `khilā`/`खिला` (`L2:B`) | `khulā`/`खुला`, `khilā`/`खिला` | Complete (runtime-rendered) |
| `کھلے` | `khule`/`खुले`, `khile`/`खिले` (`L2:B`) | `khule`/`खुले`, `khile`/`खिले` | Complete (runtime-rendered) |
| `ہوا` | `havā`/`हवा`, `huā`/`हुआ` (`L1:A`) | `havā`/`हवा`, `huā`/`हुआ` | Complete |
| `میں` | `meñ`/`में`, `maiñ`/`मैं`, bad `m͠ai` | `meñ`/`में`, `maiñ`/`मैं` (`m͠ai` → `maiñ`) | **Fixed** |
| `کیا` | `kyā`/`क्या`, `kiyā`/`किया`, bad `kaun` | `kyā`/`क्या`, `kiyā`/`किया` (`kaun` quarantined) | **Fixed** |
| `تو` | `to`/`तो`, `tū`/`तू` (`L1:A`) | `to`/`तो`, `tū`/`तू` | Complete |
| `گر` | *(missing)* `गर`/`gr` | **`gar`/`गर`, `gir`/`गिर`** (`L1:A`) | **Fixed** |
| `اسے` | `use`/`उसे`, `ise`/`इसे` (`L1:A`) | `use`/`उसे`, `ise`/`इसे` | Complete |
| `کہیں` | `kaheñ`/`कहें`, `kahīñ`/`कहीं`, dup `कहीँ` | `kaheñ`/`कहें`, `kahīñ`/`कहीं` (dedupe merges dupes) | Improved |
| `جن` | Only `jin(n)`/`जिन्न` | **`jin`/`जिन`, `jinn`/`जिन्न`** (`L1:A`) | **Fixed** |
| `ملال` | *(missing)* `मलाल`/`mlāl` | **`malāl`/`मलाल`** (`L1:A`) | **Fixed** |
| `واں` | `-vāñ`/`-वां` (suffix) | **`vāñ`/`वाँ`** (`L1:A`; suffix quarantined) | **Fixed** |
| `رائیگاں` | *(missing)* rule `राईईगाँ` | **`rā.īgāñ`/`राईगाँ`** (`L1:A` & fixed rule fallback!) | **Fixed** |
| `سلاخیں` | *(missing)* rule `सलाख़ीँ`/`slāḳhīñ` | **`salāḳheñ`/`सलाख़ें`** (`morph:plural_en`, nuqta intact!) | **Fixed** |
| `گا` | *(missing)* rule `गा`/`gā` | **`gā`/`गा`** (`L1:A`) | **Fixed** |
