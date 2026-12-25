# M7.5 — AI Hybrid Diagnostics, Real-World Regression Audit & Reliability Fixes

## 1. Root Cause: Why AI Hybrid Was Unavailable in the Browser
- Local `.env` contained `SARVAM_API_KEY`, **but did not define `ALLOW_LIVE_INFERENCE`**.
- `Settings.allow_live_inference` defaulted to `False`, so `GET /api/health` returned `live_inference_enabled: false`, disabling the `AI Hybrid` toggle in `UrduInput.tsx` and restricting the browser exclusively to `Offline` mode.
- **Fix**: Enabled `ALLOW_LIVE_INFERENCE=true` in local gitignored `.env` only (committed defaults, CI, and deployment configs remain `false`).

## 2. Verified Integration & Reliability Bugs Fixed
1. **Silent fallback disguised as `"complete"`** ([hybrid_pipeline.py](file:///c:/Users/kunal/OneDrive/Desktop/Harf/backend/app/engine/hybrid_pipeline.py), [ReadingView.tsx](file:///c:/Users/kunal/OneDrive/Desktop/Harf/frontend/src/features/transliteration/ReadingView.tsx)):
   - Added explicit `metadata["execution_status"]` distinguishing `"offline"`, `"hybrid_ok"`, `"hybrid_degraded"`, and `"hybrid_failed"`.
   - Any degraded or failed live run now sets top-level `status = "partial"` and displays an honest warning banner in the UI instead of pretending HTTP 200 means successful AI inference.
2. **Default mode UX** ([App.tsx](file:///c:/Users/kunal/OneDrive/Desktop/Harf/frontend/src/App.tsx)):
   - Defaults to `AI Hybrid` when `GET /api/health` reports `live_inference_enabled: true`, displaying the Sarvam AI processing notice before submission. Never auto-submits and never overrides a manual `Offline` click.
3. **False L3 skeleton rejection on `U+0658`** ([unicode_utils.py](file:///c:/Users/kunal/OneDrive/Desktop/Harf/backend/app/linguistics/unicode_utils.py)):
   - Added `U+0658` (`ARABIC MARK NOON GHUNNA`) to `VOCALISATION_MARKS` so valid L3 vocalisations like `چن٘گ` (`chang` / `चंग`) are no longer rejected as altered consonantal skeletons.

## 3. Direct API vs. Vite Proxy Parity (`dev_sher.json`)
- `GET http://127.0.0.1:8000/api/health` == `GET http://127.0.0.1:5173/api/health` (`HEALTH MATCH: True`).
- `POST /api/transliterate` (`hybrid`, `contrastive=true`): identical HTTP `200`, `7` calls, **`₹0.057782` ex-GST**, exact `dev_sher` match on both direct backend and Vite proxy.

## 4. Controlled Comparison on Two Unseen Owner-Selected Couplets
*Stored strictly in gitignored `local_cache/m7_5_regression/couplets.json` (absent from `Harf_Reference`; **zero reference answers sent to providers**). Only raw Urdu text was transmitted.*

### Case `REG01` (`نہ کی سامان عیش و جاہ نے تدبیر وحشت کی / ہوا جام زمرد بھی مجھے داغ پلنگ آخر`)
- **Offline** (`partial`, `3` OOV: `جاہ`, `تدبیر`, `وحشت`):
  - Deva: `न की सामान ऐश ओ जाह ने तदबीर वहशत की / हवा जाम ज़ुमुर्रुद भी मुझे दाग़ पलंग आख़िर`
  - Roman: `na kī sāmān 'aiś o jāh ne tdbīr ohsht kī / havā jām zumurrud bhī mujhe dāġ palaṅg āxir`
- **Hybrid (no contrastive)** (`2` calls, `₹0.027817`):
  - Deva: `न की सामान-ए-ऐश-ओ-जाह ने-ए-तद्बीर-ए-वह्शत की / हुआ जाम-ए-ज़ुमुर्रुद भी मुझे दाग़-ए-पलंग आख़िर` *(false `ने-ए-`!)*
  - Roman: `na kī sāmān-e-'aiś-o-jāh ne-e-tadbīr-e-vaḥśat kī / huā jām-e-zumurrud bhī mujhe dāġ-e-palaṅg āxir`
- **Hybrid WITH contrastive (production)** (`10` calls, `₹0.068518`, `6,517.7 ms`):
  - Deva: `न की सामान-ए-ऐश-ओ-जाह ने तद्बीर-ए-वह्शत की / हुआ जाम-ए-ज़ुमुर्रुद भी मुझे दाग़-ए-पलंग आख़िर`
  - Roman: `na kī sāmān-e-'aiś-o-jāh ne tadbīr-e-vaḥśat kī / huā jām-e-zumurrud bhī mujhe dāġ-e-palaṅg āxir`
  - **Targets hit**: `سامان-ए-ऐश`, `ऐश-ओ-जाह`, `हुआ (huā)`, `जाम-ए-ज़ुमुर्रुद`, `दाग़-ए-पलंग`, `tadbīr`, false `ने-ए-` eliminated! *(Nuance: `tadbīr-e-vahshat` inserted Izāfat where owner ref wrote `तदबीर वहशत`; both grammatical forms occur.)*

### Case `REG02` (`اسدؔ پردے میں بھی آہنگ شوق یار قائم ہے / نہیں ہے نغمے سے خالی خمیدن ہائے چنگ آخر`)
- **Offline** (`partial`, `2` OOV: `خمیدن`, `چنگ`):
  - Deva: `'असद' पर्दे में भी आहंग शौक़ यार क़ाइम है / नहीं है नग़मे से ख़ाली ख़मीदन हाय चनग आख़िर`
  - Roman: `'asad' parde meñ bhī āhaṅg shauq yār qāim hai / nahīñ hai naġme se xālī ḳhmīdn hāe chng āxir`
- **Hybrid (no contrastive)** (`2` calls, `₹0.027037`, `invalid_r_length:17!=18`, `U+0658` rejected `چن٘گ`):
  - Deva: `'असद' पर्दे में भी-ए-आहंग-ए-शौक़-ए-यार क़ाइम है / नहीं है नग़मे से ख़ाली ख़मीदन हाय चनग आख़िर` *(false `भी-ए-`!)*
- **Hybrid WITH contrastive (production)** (`11` calls, `₹0.081687`, `2,926.75 ms`, `invalid_r_length:17!=18` recovered safely):
  - Deva: `'असद' पर्दे में भी आहंग-ए-शौक़-ए-यार क़ाइम है / नहीं है नग़मे से ख़ाली ख़मीदन हाय चंग आख़िर`
  - Roman: `'asad' parde meñ bhī āhaṅg-e-shauq-e-yār qāim hai / nahīñ hai naġme se xālī khamīdan hāe chang āxir`
  - **Targets hit**: `'असद'`/`'asad'` takhallus, chained consecutive Izāfat **`आहंग-ए-शौक़-ए-यार`**, `चंग`/`chang`, false `भी-ए-` eliminated!
  - **True remaining miss**: **`خمیدن ہائے چنگ`** → `ख़मीदन हाय चंग` instead of **`ख़मीदन-हा-ए-चंग`** (`khamīdan-hā-e-chang`).

## 5. Persian Construction & Roman Notation Findings
1. **Consecutive Izāfat (`آہنگ شوق یار`) & mixed Atf+Izāfat (`سامان عیش و جاہ`)**: Both the M2 IR and production contrastive engine handle chained Izāfat and Atf cleanly!
2. **Persian plural + Izāfat (`خمیدن ہائے چنگ`)**: Fails because `ہائے` is resolved in L2 as the standalone interjection `('हाय', 'hāe')`, and no contextual rule detects Persian plural suffix `ہائے` (`-hā-e-`) after a Persian infinitive/noun.
3. **Origin of observed Roman defects**:
   - `tdbīr`, `ohsht`, `khmīdn`, `chng` → **OOV character fallback** in Offline mode (resolved by L3 in Hybrid).
   - `āxir`, `xālī`, `dāġ`, `naġme`, `'aiś`, `āhaṅg`, `palaṅg` → **raw upstream L2 `qmmughal/urdu-open-lexicon` Romanisation** (corresponding Devanagari is completely accurate!).
   - `vaḥśat` / `khamīdan` → **L3 prompt Roman notation drift**.

### Proposed Source-Aware Roman Editorial Normalisation Policy (for M8 — no blind global replacements!)
- Apply **only to provenance-tagged `L2:qmmughal/urdu-open-lexicon` and `L3` readings** (never mutate `L1` curated entries or human-verified gold!):
  - `x` → `ḳh` when Devanagari counterpart contains `ख़` (`U+0916 U+093C`).
  - `ġ` (without `h`) → `ġh` when Devanagari counterpart contains `ग़` (`U+0917 U+093C`).
  - `ś` → `sh` when Devanagari counterpart contains `श` (`U+0936`).
  - `ṅg` → `ng` (preserving nasal consonant distinction).
  - Pin Harf's Roman diacritic table inside `unknown_resolver.py`'s compact prompt to avoid `ḥ`/`ś`/`kh` drift in L3 proposals.

## 6. M8 Priorities Recommended
1. Add **Persian plural `-hā-e-` (`ہائے`) contextual construction rule** (with negative interjection cases!).
2. Implement **Devanagari-verified, source-aware L2/L3 Roman notation normaliser** + L3 prompt convention table.
3. Expand local L2 lexicon coverage for classical poetic vocabulary (`جاہ`, `تدبیر`, `وحشت`, `خمیدن`, `چنگ`).
4. Complete human review of HarfBench couplets before quoting held-out accuracy numbers.
