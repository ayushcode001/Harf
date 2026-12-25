# M6 Boundary Refinement & Controlled Ablation Results

*All M6 experiments used **ONLY** permission-cleared development data (`data/fixtures/dev_sher.json`, `evaluation/experiments/dev_probes.json`, `evaluation/experiments/m6_boundary_suite.json`). Zero private verses from `data/private/Harf_Reference/` were sent to external APIs. These are exploratory development measurements, **NOT** held-out human-verified benchmark scores.*

**Total M6 live API expenditure**: **₹0.669678 ex-GST** (2.2% of ₹30.00 ceiling; ledger/results in gitignored `local_cache/m6_experiments/m6_summary.json`).

---

## 1. Controlled Ablation on `dev_sher.json` (`R0`–`R5`)

| Run | Configuration | Status | Cost (₹ ex-GST) | Devanagari / Roman Output | Observation |
| --- | --- | --- | ---: | --- | --- |
| `R0` | Frozen M5 `H4` (`deepseekv4.1-flash-1017`, compact `r`/`b`) | `complete` | 0.014642 | `kyā vaj.h kaheñ ḳhūñ-shudan dil kī piyāre / dekho to ho ā.īne meñ tum jumbish lab ko` | Missed both implicit Izāfats (`شدن دل`, `جنبش لب`). |
| `R1_sarvam105b` | M6.1 fallback fix only (`sarvam-105b`) | `complete` | 0.007708 | `kyā vaj.h kaheñ ḳhūñ-shudan dil kī piyāre / dekho to ho ā.īne meñ tum jumbish lab ko` | Model returned `invalid_r_length:16!=17`, `invalid_b_length:16!=15`, **yet 0 words degraded to `E0`** (fixed M5 bug where 8 words dropped to `कीअ / ख़ोँ / पीअरे / मीँ`). |
| `R1_deepseek` | M6.1 fallback fix only (`deepseekv4.1-flash-1017`) | `complete` | 0.015468 | Same as `R0` | All 17 pronunciations clean; both implicit Izāfats missed. |
| `R2_lexmeta` | `R1` + POS/etymology/tier tags in compact prompt | `complete` | 0.018030 | Same as `R0` | Lexical metadata alone inside abstract `r`/`b` format did **not** recover implicit Izāfat. |
| `R3_grammar` | `R2` + `m6_compact_rb_grammar_v1` prompt + postp guard | `complete` | 0.019626 | `kyā-e-vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre / dekho to ho ā.īne meñ tum-e-jumbish-lab ko` | Recovered `شدن-ए-दिल`, but over-inserted false Izāfat on `kyā-e-vaj.h` and `tum-e-jumbish-lab`. |
| `R4_mwe` | `R3` + MWE phrase evidence (`mwe_matches_count=0` on `dev_sher`) | `complete` | 0.019626 | `kyā vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre / dekho to ho ā.īne meñ tum-e-jumbish-e-lab ko` | API variance (not MWE — 0 MWE rows matched `dev_sher`); still kept false `tum-e-jumbish-e-lab`. |
| **`R5_contrastive_ds`** | `R4` + **contrastive local-window selection (`deepseekv4.1-flash-1017`)** | **`complete`** | **0.057782** | **`क्या वजह कहें ख़ूँ-शुदन-ए-दिल की पियारे / देखो तो हो आईने में तुम जुम्बिश-ए-लब को`** (`kyā vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre / dekho to ho ā.īne meñ tum jumbish-e-lab ko`) | **Exact development-fixture match** (7 API calls, 2,208.76 ms, 0 warnings, 0 script leakage, 0 hardcoded couplets). |
| `R5_contrastive_105b` | `R4` + contrastive local-window selection (`sarvam-105b`) | `complete` | 0.034566 | `kyā vaj.h kaheñ-ḳhūñ-shudan dil kī piyāre / dekho to ho ā.īne meñ tum jumbish-e-lab ko` | Recovered `jumbish-e-lab`, missed `shudan-e-dil`, false hyphen `kaheñ-ḳhūñ-shudan`. |

---

## 2. 32-Case Contrastive Boundary Suite (`evaluation/experiments/m6_boundary_suite.json`)

| Method / Model | Order | Accuracy | `ATF` | `COMPOUND` | `IZAFAT` | `SPACE` | Izāfat Prec | Izāfat E2E Rec | Izāfat Sel Rec | Order Agree |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`deepseekv4.1-flash-1017` (contrastive)** | `rot_0` | **29/32 (90.62%)** | 4/4 | 3/6 | **13/13** | **9/9** | 92.86% (1 FP) | **100.0%** | 100.0% | **30/32** |
| `deepseekv4.1-flash-1017` (contrastive) | `rot_1` | 28/32 (87.50%) | 4/4 | 3/6 | 12/13 | **9/9** | 85.71% (2 FP) | 92.31% | 92.31% | 30/32 |
| `sarvam-105b` (contrastive) | `rot_0` | 16/32 (50.00%) | 4/4 | 0/6 | 4/13 | 8/9 | 100.0% (0 FP) | 30.77% | 33.33% | 24/32 |
| `sarvam-105b` (contrastive) | `rot_1` | 21/32 (65.62%) | 4/4 | 2/6 | 7/13 | 8/9 | 100.0% (0 FP) | 53.85% | 53.85% | 24/32 |
| `sarvam-prism` (`POST /v2/systemone`) | `fwd` | 21/32 (65.62%) | 4/4 | **0/6** | 11/13 | 6/9 | 68.75% (5 FP) | 84.62% | 84.62% | **32/32** |
| `sarvam-prism` (`POST /v2/systemone`) | `rev` | 21/32 (65.62%) | 4/4 | **0/6** | 11/13 | 6/9 | 68.75% (5 FP) | 84.62% | 84.62% | **32/32** |

*Takeaway*: Reformulating implicit Izāfat recovery as **concrete local-window contrastive selection** (`A/B/C`) with `deepseekv4.1-flash-1017` outperformed both abstract `r`/`b` codes and `sarvam-prism` by **+25 percentage points**, with strong rotation stability (`30/32`) and `9/9` negative-`SPACE` precision.

---

## 3. `R4` Results on 16 Original Dev Probes (`dev_probes.json`)

- **Summary**: `16/16 complete`, `0 partial`, `0 unresolved`, `0 script leakage`, `19` calls, `₹0.130448` ex-GST, avg latency `279.77 ms`.
- **Notable improvements over M5**: `P01` `jumbish-e-lab`, `P02` `nūr-e-chashm-e-dil`, `P05` `havā chal rahī hai` (previously `chl rhī` unresolved).
- **Remaining honest errors**: `P08` (`علم بلند ہوا` → `ilm` instead of `alam`), `P12` (`خون` → `xūn` raw L2 Romanisation instead of `ḳhūn`; Devanagari `ख़ून` is correct).

---

## 4. M7 Frontend Integration Contract (`POST /api/transliterate`)

Backward-compatible request:
```json
{
  "text": "جنبش لب",
  "mode": "offline | hybrid | hybrid_prism | diagnostic",
  "verified_bahr": null
}
```

Response (`diagnostics` is `null` unless `mode == "diagnostic"`, never exposes prompts, keys, or raw provider reasoning):
```json
{
  "original": "جنبش لب",
  "devanagari": "जुम्बिश-ए-लब",
  "roman": "jumbish-e-lab",
  "status": "complete | partial",
  "warnings": [],
  "unresolved": [],
  "metadata": {
    "method": "m6_diagnostic",
    "latency_ms": 1.2,
    "api_calls": 0,
    "estimated_cost_inr": 0.0,
    "selection_provenance": {
      "trusted_l1": 2,
      "open_l2_tier_a": 0,
      "open_l2_tier_b": 0,
      "model_selected": 0,
      "model_l3": 0,
      "morph_hint": 0,
      "fallback": 0,
      "unresolved": 0,
      "review_required": 0
    },
    "mwe_matches_count": 0,
    "cross_script_issues": [],
    "prosody_check": null
  },
  "diagnostics": {
    "tokens": [],
    "boundaries": [],
    "mwe_matches": [],
    "selection_provenance": {},
    "cross_script_issues": [],
    "prosody_check": null
  }
}
```
