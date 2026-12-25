# M5 Error Analysis & M6 Priorities

## 1. What M5 Solved Completely
- **Multi-script leakage (`E13`)**: **`0` occurrences** across all `H0`–`H4` runs (down from multi-script Perso-Arabic + Bengali leakage in M4 `sarvam-105b` E2). Deterministic rendering from shared M2 IR completely eliminated script contamination.
- **Nested-schema truncation**: Compact `{"r": [...], "b": [...]}` hit **`100%` valid JSON** on `deepseekv4.1-flash-1017` (`16/16` probes + `dev_sher`) and dropped `sarvam-105b` errors from `81%` truncation down to `18.75%` (`3/16` invalid array lengths).
- **Unknown-word handling (`E18`)**: `H4` (`H2` + bounded L3 fallback) resolved all remaining OOV probes (`16/16 complete`, `0 unresolved`) while keeping unverified L3 proposals strictly quarantined in `l3_fallback_cache`.
- **Lexicon OOV gap**: L1+L2 SQLite import (`8,623` readings) lifted private aggregate token coverage from **`33.85%` → `71.52%`** (`10.88%` → `55.86%` unique).
- **Exact `dev_sher` word pronunciations**: `H2`/`H4` nailed `kyā`, `vaj.h`, `kaheñ`, `ḳhūñ-shudan`, `dil`, `kī`, `piyāre`, `dekho`, `ā.īne`, `meñ`, `jumbish`, `lab`, `ko` with zero warnings.

## 2. Remaining Linguistic Errors
1. **Implicit Izāfat under-recall (`E05`) in compact selector**:
   - On `dev_sher`, `H2` predicted `S` (`SPACE`) for both `شدن دل` and `جنبش لب` (producing `ḳhūñ-shudan dil` / `jumbish lab` instead of `ḳhūñ-shudan-e-dil` / `jumbish-e-lab`).
   - On `P01` (`جنبش لب`) and `P02` (`نورِ چشم دل`), `H2` preserved explicit `نورِ` (`نور-ए-चश्म`) but predicted `S` for implicit `جنبش لب` and `چشم دل`.
   - **Root cause**: The compact `{"t": ..., "p": ...}` payload stripped POS & etymology (`Persian`/`Arabic`) metadata and gave zero boundary cues for Persian noun-noun/noun-adjective *ezafe*!
2. **`sarvam-105b` compact array-length mismatch (`H1`)**: `invalid_b_length: 17!=15` on `dev_sher` caused fallback to deterministic defaults (`8` unresolved tokens).
3. **`sarvam-prism` blind spots**: `COMPOUND` (`0/3`) and postposition false-positive `غم کی شام → IZAFAT` (`0.745` conf).
4. **Remaining private OOV (`276/969` tokens, `28.48%`)**: Mostly poetic inflections not covered by `lexicon` headwords.

## 3. Recommended M6 Priorities
1. **Pass POS & etymology tags (`Persian`/`Arabic`/`Indo-Aryan`)** from `LexicalStore` into the compact selector prompt's `p` boundary entries — this directly addresses `E05` without hardcoding any couplet!
2. **Enrich compound lexicon** with common Persian/Urdu compound pairs (`خوں-شدن`, etc.) and consider a clean `inflections` filter from `qmmughal/urdu-open-lexicon` to shrink the `28.48%` private OOV gap.
3. **Human-review at least 30–50 shers** in `data/private/harfbench/reviews/review_sheet.tsv` to move from exploratory dev checks to genuine held-out HarfBench scoring.
4. **Build minimal M7 React literary reading UI** consuming `POST /api/transliterate` once M6 lifts implicit Izāfat recall.
