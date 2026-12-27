# M9.6.2 — Error Analysis & Remaining Limitations

## 1. Error Classification (Post-M9.6.2)

- **Resolved verified defects**:
  1. `U+0360` combining double tilde (`m͠ai`, `h͠ai`, `bha͠ucāl*` → `maiñ`, `haiñ`, `bhauñchāl*`).
  2. `ئی` double-vowel emission (`رائیگاں`, `آئینے`, `کوئی`, `گئی`, `نئی` → single `ई`).
  3. Native Urdu infinitive/participle medial halants (`کَرْنے`→`करने`, `تُھوکْنی`→`थूकनी`).
  4. Word-initial bare `ا` + short vowel (`اَسْماء`→`अस्मा`).
  5. `کیا`→`kaun`, non-word symbols (`۰`, `ع`, `ۓ`, `؃`, `ؠ`), and leading-hyphen suffixes (`-vāñ`, `-kār`, etc.) quarantined to `Tier C`.
  6. Missing core readings (`جن` `jin`, `واں` `vāñ`, `گر` `gar`/`gir`, `ملال`, `رائیگاں`, `گا`/`گی`/`گے`) added to curated `L1`.
  7. Surface-only `l3_fallback_cache` collision resolved via `l3_candidate_cache` + `l3_decision_cache`.
- **Remaining limitations (honestly open)**:
  1. **`1,499 / 9,700` (`15.45%`)** tokens remain unknown even with `enable_morph_candidates=True` (low-frequency vocabulary / classical loans).
  2. **`L2:B` chandrabindu vs anusvara duplicates** (e.g. `کہیں` emits both `कहीं` and `कहीँ`) are not automatically merged because Devanagari nasal markers differ at code-point level.
  3. **Editorial convention gap**: Reference Roman uses `T`/`D` and mixed `ā`/`aa`, explaining part of the gap between usable coverage (`84.55%`) and both-script exact oracle (`68.29%`).
  4. **`Harf104.xlsx` absent** in all 3 allowed paths (`data/private/Harf104.xlsx`, `data/private/Harf104_Local/data/private/Harf104.xlsx`, `Harf104_Local/data/private/Harf104.xlsx`).
  5. **Production DB swap not yet performed**: `local_cache/lexicon.sqlite3` remains untouched for rollback; switch `LEXICON_DB_PATH=local_cache/lexicon_m9_6_2.sqlite3` (or run importer after stopping dev server) when ready.
  6. **Offline oracle recall ≠ live hybrid accuracy**: contextual disambiguation accuracy (e.g. choosing `havā` vs `huā`, `meñ` vs `maiñ`, `jin` vs `jinn`) still requires a live/held-out evaluation after owner authorisation.
  7. **Future auxiliary `2:1` boundary joining**: `گا`/`گی`/`گے` are now independent `L1` tokens; optional joined display rendering at the boundary layer is deferred.
