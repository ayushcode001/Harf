# M8 — Izāfat Error Analysis & Remaining Failures

All items below come directly from `local_cache/m8_experiments/m8_summary.json` (`inv=0`) and live `POST /api/transliterate` verification.

## 1. Confirmed Remaining Failures in `I4` (Production Default)

| Category | Case(s) | Observed | Expected | Root Cause |
| --- | --- | --- | --- | --- |
| **Vowel-final `-e-` duplication** (`4/8`!) | `VF01` (`صدائے دل`), `VF02` (`دعائے سحر`), `VF03` (`بوئے گل`), `VF04` (`بلائے جاں`), `C3_04` (`رنگ بوئے گل چمن`) | `SPACE` or `COMPOUND` | `IZAFAT` | Renderer kept trailing `e` in `sadāe`/`būe` and generated ugly doubled candidate `sadāe-e-dil`, causing the model to reject Izāfat! **Top M9 fix**: strip duplicate trailing `-e` in Roman/Devanagari candidate preview when `is_vowel_final_izafat_candidate()` is true (`ṣadā-e-dil`, `bū-e-gul`). |
| **Poetic inversion FP** | `REG01` / `PI01` (`تدبیر وحشت کی`) | `तद्बीर-ए-वह्शत की` (`IZAFAT`) | `तदबीर वहशत की` (`SPACE`) | Both `I4`, `I6` (prose paraphrase), and `I7` (2nd-pass verifier) kept Izāfat because `tadbīr-e-vahshat kī` is locally plausible in classical Urdu; distinguishing *"tadbīr for vahshat"* vs *"of the tadbīr of vahshat"* requires broader poetic semantics. |
| **Mixed Izāfat + Atf** (`1/6` in `I4`, `3/6` in `I6`) | `IA01` (`سامان عیش و جاہ`), `IA03`, `IA04`–`IA06` | `SPACE` at the Izāfat boundary adjacent to folded `و` | `IZAFAT` | When `و` is folded into an `ATF` slot, the adjacent `pair_slot` was evaluated in a shorter isolated window without seeing the full `NP-e-(X-o-Y)` or `(X-o-Y)-e-NP` phrase simultaneously! *(Note: in full-couplet `REG01` `POST /api/transliterate`, `سامان-ए-ऐश-ओ-जाह` succeeded!)* |
| **False Izāfat on compounds** | `A08` (`خوب صورت منظر`) | `IZAFAT` | `COMPOUND, SPACE` | `خوب صورت` is not in `lex_compounds`, so the model inserted Izāfat (`I6` fixed `A08` idx 0 to `COMPOUND`!). |
| **Single noun-adj / noun-noun FN** | `N09` (`داغ پلنگ`), `A06` (`عالم تنہا`), `A07` (`قلم شکستہ`), `C3_05` (`یاد شب ہجر جاناں`) | `SPACE` / `COMPOUND` | `IZAFAT` | Ambiguous short phrases without full-couplet context. *(Note: in full-couplet `REG01`, `داग़-ए-पलंग` succeeded!)* |

## 2. Structural & Operational Findings
- **Token Factory RPM Limit**: Concurrent bursts (`max_workers=6`) or >~100 rapid sequential requests/min triggered `HTTP 429`. Offline evaluation scripts now pace at `0.65s`; production `SarvamClient` stays `max_retries=0` and degrades honestly via `execution_status="hybrid_degraded"` / `"hybrid_failed"`.
- **Option-order sensitivity (`ROT1-16`)**: `11/16` agreement across rotated option labels on the hardest ambiguous cases — borderline decisions are not yet completely order-invariant.
- **L2 Romanisation drift still present**: `REG01`/`REG02` still show `āxir`, `xālī`, `dāġ`, `naġme`, `'aiś`, `vaḥśat` (scheduled for Devanagari-verified source-aware normaliser).
- **Still 0 human-approved gold couplets**: `data/private/m8_review/izafat_review_sheet.tsv` (`110` rows) awaits owner review.
