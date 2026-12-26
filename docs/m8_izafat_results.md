# M8 — Izāfat Reconstruction & Persian Grammatical Analysis Results

*Evaluated on `evaluation/experiments/m8_izafat_suite.json` (**110 original/permission-cleared development constructions across 16 categories** — provisional developer-authored labels, **NOT** human-verified gold benchmark; `0` human-approved held-out couplets yet).*

- **Human Review Sheet (UTF-8-BOM TSV, gitignored)**: `data/private/m8_review/izafat_review_sheet.tsv` (`0` rows auto-approved).
- **M8 Total Live API Spend**: **`₹3.367324` ex-GST** (6.7% of ₹50.00 M8 ceiling; includes initial burst-throttled run, clean paced `I0`–`I8` runs, probes, and final live `POST /api/transliterate` verification).

---

## 1. Controlled Ablations (`110`-Case Suite, `deepseekv4.1-flash-1017`, `inv=0`)

| Run | Configuration | Exact Case Match | Izāfat Prec | Izāfat Rec | **Izāfat F1** | FP | FN | Complete Chain | Persian Plural (`ہائے`) | Explicit Izāfat | Cost (₹ ex-GST) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `I0` | Frozen M7.5 baseline (`m6_contrastive_v1`, old explicit check) | `62/110` (`56.4%`) | `0.942` | `0.707` | `0.807` | `4` | `27` | `10/13` | `0/8` | `7/7` | `0.5330` |
| **`I4` (prod)** | **`I1` explicit + `I2` Persian `ہائے` + joint phrase selector** | **`90/110` (`81.8%`)** | **`0.962`** | **`0.815`** | **`0.882`** | `3` | **`17`** | **`10/13`** | **`8/8`** | **`7/7`** | **`0.3914`** |
| `I6` | `I4` + internal Urdu prose-paraphrase instruction | `90/110` (`81.8%`) | **`0.974`** | `0.804` | `0.881` | **`2`** | `18` | `8/13` | **`8/8`** | **`7/7`** | `0.5084` |
| `I7` | `I6` + batched 2nd-pass false-positive verifier *(rejected)* | `90/110` (`81.8%`) | `0.973` | `0.793` | `0.874` | `2` | `19` | `7/13` | `8/8` | `7/7` | `0.7340` |

### Category Breakdown (`I0` → `I4` → `I6`)
- `explicit_izafat`: `8/8` → **`8/8`** → **`8/8`** (100% incl. `E07` internal-zer negative `کِتاب`!)
- `silent_he`: `8/8` → **`8/8`** → **`8/8`** (100% incl. `ۂ`, `ۂ`, `هٔ`!)
- `urdu_postpositions`: `8/8` → **`8/8`** → **`8/8`**
- `persian_plural_izafat`: `0/8` → **`8/8`** → **`8/8`** (`+100%`!)
- `interjections`: `0/5` → **`5/5`** → **`5/5`** (`ہائے رے قسمت`, `ہائے میں مر گیا` preserved!)
- `adj_nouns_no_izafat`: `1/7` → **`7/7`** → **`7/7`**
- `verb_noun_no_izafat`: `1/6` → **`6/6`** → **`6/6`**
- `compounds`: `4/7` → `6/7` → **`7/7`**
- `implicit_noun_noun`: `9/10` → `9/10` → `9/10`
- `vowel_final`: `4/8` → `4/8` → `4/8` *(all 4 misses caused by `-e-` duplication `ṣadāe-e-dil` — see error analysis!)*
- `izafat_with_atf`: `2/6` → `1/6` → `3/6`

## 2. Model Comparison (`32`-Case Stratified Subset, `I6`) & Repeatability
- **`deepseekv4.1-flash-1017`**: **`26/32` (`F1=0.885`)**
- **`sarvam-105b`**: `24/32` (`F1=0.808`, `₹0.0120`)
- **Option-order repeatability (`ROT1-16`, 16 hardest ambiguous cases)**: **`11/16` agreement** (`₹0.0865`) — borderline cases still show measurable rotation sensitivity.
- **Operational finding**: Token Factory DeepSeek burst-throttled (`HTTP 429`) when called with `max_workers=6` or >~100 rapid sequential calls/min; adding 0.65s pacing in the offline benchmark script eliminated all 429 drops (`inv=0`). Production `SarvamClient` retains `max_retries=0`.

## 3. Optional Prosody Check (`I8`, offline, `₹0.00`)
- `mutaqarib_musamman_salim` (`=--=--=--=--`): synthetic base `=--=--=--=-` with/without Izāfat both yielded distance `1` (`incompatible`); missing Bahr cleanly returned `status="unsupported"`. Kept strictly optional P2.

## 4. Live Production `POST /api/transliterate` Before & After (`I1`+`I2`+`I4`)

| Case | Status / Cost | Actual Devanagari / Roman Output |
| --- | --- | --- |
| **`dev_sher.json`** | `complete` / `hybrid_ok`, `6` calls, **`₹0.044754`** *(was `₹0.057782`)* | `क्या वजह कहें ख़ूँ-शुदन-ए-दिल की पियारे / देखो तो हो आईने में तुम जुम्बिश-ए-लब को` (`kyā vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre / dekho to ho ā.īne meñ tum jumbish-e-lab ko`) — **0 warnings** |
| **`REG01`** | `complete` / `hybrid_ok`, `7` calls, **`₹0.043294`** *(was `₹0.068518`, 2.76 s)* | `न की सामान-ए-ऐश-ओ-जाह ने तद्बीर-ए-वह्शत की / हुआ जाम-ए-ज़ुमुर्रुद भी मुझे दाग़-ए-पलंग आख़िर` (`na kī sāmān-e-'aiś-o-jāh ne tadbīr-e-vaḥśat kī / huā jām-e-zumurrud bhī mujhe dāġ-e-palaṅg āxir`) — **FP `तद्बीर-ए-वह्शत` remains** |
| **`REG02`** | `partial` / `hybrid_degraded` (`invalid_r_length:17!=18` safely recovered), `8` calls, **`₹0.047882`** *(was `₹0.081687`)* | `'असद' पर्दे में भी आहंग-ए-शौक़-ए-यार क़ाइम है / नहीं है नग़मे से ख़ाली ख़मीदन-हा-ए-चंग आख़िर` (`'asad' parde meñ bhī āhaṅg-e-shauq-e-yār qāim hai / nahīñ hai naġme se xālī khamīdan-hā-e-chang āxir`) — **`ख़मीदन-हा-ए-चंग` FIXED!** |

## 5. Production Decision & Acceptance Target Check
- **Selected production default**: **`I4` (`enable_persian_plural=True` + `enable_joint_phrase=True` + `I1` word-final explicit Izāfat)** — highest overall F1 (`0.882`), highest recall (`0.815`), best chain accuracy (`10/13`), `8/8` Persian plural, `7/7` explicit Izāfat, and **26.6% cheaper** than `I0`.
- **Rejected**: `I7` batched verifier (lowered F1 `0.881 → 0.874`, lowered chains `8/13 → 7/13`, `+44%` cost).
- **Acceptance criteria honesty check**:
  - Explicit Izāfat preservation: **100%** (`7/7` + `1/1` internal-zer negative) ✓
  - Izāfat Precision ≥ 95%: **96.2%** on provisional dev suite *(not yet human-reviewed gold)*
  - Izāfat Recall ≥ 95%: **81.5%** — **target NOT yet met** (driven mainly by vowel-final `صدائے`/`بوئے` duplication & `izafat_with_atf`!).
  - Cross-script consistency & source preservation: **100%** ✓
