# Model-First Live Comparison Results (`A0` vs `A3` vs `A5`)

**Date**: 29 December 2026 (IST)  
**Model**: `deepseekv4.1-flash-1017` (Sarvam Token Factory, `temperature=0`, `reasoning_effort="none"`)  
**Suite**: `evaluation/experiments/model_first_regression_suite.json` (`14` independently authored public-safe synthetic cases, `22` lines, `120` expected words per script).  
**Spend**: `₹0.447056` (initial `A0` run prior to `complete_chat` fix) + **`₹0.994961`** (full `A0`/`A3`/`A5` saved run in gitignored `local_cache/model_first_eval_v1.json`) = **`₹1.442017` ex-GST** (under authorised `₹2.50` cap). Cumulative M0–Model-First spend: **`₹13.279878` ex-GST** (`1.2%` of 1,100 credits).  
**Constraints honoured**: Zero lexical expansion, zero private data or `scan_04.png` access, zero reference answers sent to the model, `A0` production & frontend untouched.

> [!IMPORTANT]
> These `14` cases are **exploratory synthetic development fixtures**, NOT a blind held-out benchmark. Do not extrapolate universal 100% accuracy from a small suite.

---

## 1. Head-to-Head Aggregate Results (`14` Cases, Raw Numerators/Denominators)

| Metric | `A0` *(Frozen Hybrid)* | **`A3`** *(Expert Prompt + Ghazal Context, 0-shot)* | `A5` *(Open-Vocab Aligned Spans)* |
| --- | ---: | ---: | ---: |
| **Exact both (`D & R`)** | `0 / 14` (0.0%) | **`7 / 14` (50.0%)** | `3 / 14` (21.4%) |
| **Exact sher Devanagari** | `2 / 14` (14.3%) | **`9 / 14` (64.3%)** | `4 / 14` (28.6%) |
| **Exact sher Roman** | `1 / 14` (7.1%) | **`8 / 14` (57.1%)** | `4 / 14` (28.6%) |
| **Exact lines (D / R)** | `8/22` / `7/22` | **`17/22` / `14/22`** | `7/22` / `7/22` |
| **Exact words Devanagari** | `80 / 120` (66.7%) | **`115 / 120` (95.8%)** | `66 / 120` (55.0%) |
| **Exact words Roman** | `80 / 120` (66.7%) | **`111 / 120` (92.5%)** | `64 / 120` (53.3%) |
| **Homograph key hits** | `6 / 8` (75.0%) | **`8 / 8` (100.0%)** | `7 / 8` (87.5%) |
| **Forbidden orphan-hyphen cases** | `1` (`हो -गी`) | **`0`** | `0` |
| **Validation error cases** | `0` | **`0`** | `2` (`duplicate_izafat_connector`) |
| **Cross-script disagreement** | `0` | **`0`** | `0` |
| **Unresolved spans** | `1` | **`0`** | `0` |
| **Total API calls** | `67` | **`14`** (-79.1%) | `16` |
| **Total latency** | `26.30 s` | **`17.38 s`** (-33.9%) | `24.46 s` |
| **Total est. cost (ex-GST)** | `₹0.393989` | **`₹0.150198`** (**-61.9%**) | `₹0.450774` |

---

## 2. Why `A3` Beat `A0` So Decisively (Root-Cause Proof)

Every single major failure of `A0` traced directly back to our M9.6.3/Model-First code audit:

1. **Dictionary leakage & English contamination in `A0`**:
   - `SYN-OCR-02` (`آ س مان کا رنگ نیلا ہے`): `A0` output **`आ equivalent स मान`** / **`alif madda sīn mān`** (raw Wiktionary gloss leaking from standalone letters `آ`/`س`!).
   - **`A3`** output **`आसमान का रंग नीला है` / `āsmān kā rang nīlā hai`** cleanly.
2. **Closed-candidate homograph errors & cross-script drift in `A0`**:
   - `SYN-HOM-01` (`شکن`): `A0` → `शकुन` / `shakun`; **`A3`** → **`शिकन` / `shikan`**.
   - `SYN-HOM-02` (`اس محفل`): `A0` → `उस`; **`A3`** → **`इस` (EXACT)**.
   - `SYN-HOM-03` (`ہوا چلی`): `A0` → `चिली` / `chilī`; **`A3`** → **`चली` / `chalī`**.
   - `SYN-HOM-04` (`جن راہوں`): `A0` → **cross-script mismatch (`जिन्न` vs `jin`)**; **`A3`** → **`जिन` / `jin` (EXACT)**.
   - `SYN-HOM-05` (`کھلے` × 2): `A0` → `खुले` twice; **`A3`** → **`खिले` (blossomed) & `खुले` (open)**.
   - `SYN-GRAM-03` (`اسی غم کی`): `A0` → **`अस्सी ग़म की` ("eighty griefs")**; **`A3`** → **`उसी ग़म की` (EXACT)**.
3. **Contextual Izāfat & Morphology**:
   - `SYN-GRAM-01` (`چشمِ نم کی ... چشم نم ہے`): `A0` falsely inserted Izāfat in line 2 (`चश्म-ए-नम है`); **`A3`** kept line 1 (`चश्म-ए-नम की`) and line 2 (`चश्म नम है`).
   - `SYN-MORPH-01/02`: `A0` emitted `हो -गी`, `आईँ गे`, `में सच ही कहूँ गा`; **`A3`** emitted **`होगी`, `करेगा`, `आएँगे`, `मैं सच ही कहूँगा`**.
   - `SYN-OCR-01` (`شامِغم`): `A0` → `शामिग़म`; **`A3`** → **`शाम-ए-ग़म` / `shām-e-ġham` (EXACT)**.
   - `SYN-GRAM-04` (full 4-line ghazal w/ Atf `شام و سحر` + refrain): **`A3` scored EXACT in both scripts in 1 call!**

### Honest Analysis of Remaining `A3` Non-Exact Differences
All remaining word-level differences in `A3` (`5/120` Deva, `9/120` Roman) were **editorial convention variations**, NOT pronunciation/grammar errors:
- Devanagari: `जबीं` vs `जब़ीं`, `वो` vs `वह`, `सफ़हा` vs `सफ़्हा`, `मुतमइन` vs `मुत्मइन`.
- Roman: optional internal dots (`subah` vs `sub.h`, `vāda` vs `va.da`, `mutma'in` vs `mutma.in`, `gae` vs `ga.e`, `safha` vs `saf.ha`), `rang` vs `rañg`, `vo` vs `voh`.

---

## 3. Why `A5` Underperformed `A3` (Honest Negative Result)
Asking the model to emit **both** token-level target strings (`d`/`r`) **and** explicit boundary codes (`b:"I"`, `"A"`) caused **double-connector bugs** (e.g., `चश्म-ए-ए-नम`, `शाम-ए--ए-ग़म`, `shām-o-o sahar`), dropping `A5` to `3/14` exact (`66/120` Deva words) at **3× the cost of `A3`** (`₹0.4508` vs `₹0.1502`). Notably, our deterministic validator caught `duplicate_izafat_connector` on both `SYN-GRAM-01` and `SYN-OCR-01` automatically.

---

## 4. Recommendation (Awaiting Owner Approval — Production Remains Frozen on `A0`)

- **Do NOT pursue `A5`'s split-string + boundary-code schema further.**
- **`A3` is a dramatically stronger, simpler, 2.6× cheaper, 1.5× faster primary candidate** than `A0` — AND pairing `A3`'s dual-script output with deterministic validators (`validate_dual_strings`) + optional canonical Roman normaliser (`canonicalize_roman_line`) would preserve full contextual intelligence while keeping connector/script safety and instant rollback to `A0`.
- **Recommended next step (only if owner wishes before submission)**:
  1. Keep `A0` intact as rollback & `Offline` mode intact as zero-key local fallback.
  2. Wire `A3` + deterministic validators behind `ENABLE_MODEL_FIRST_A3=true` (local opt-in flag) and run a **single quick verification check** on the permission-cleared `dev_sher.json` + one real `POST /api/transliterate` test before deciding whether to flip the default for the demo.
