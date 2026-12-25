# M6 Prosody Feasibility Report (P2 Clean-Room DP Matcher)

## 1. Implementation & Licensing
- Implemented in `backend/app/linguistics/prosody.py` as a clean-room dynamic-programming alignment matcher (`check_known_bahr_compatibility`).
- **No GPL-3.0 code vendored**: `aruuz-nigar` was NOT copied or imported.
- Accepts **explicitly supplied** target Bahr patterns (`=` short, `-` long, `?` flexible wildcard weight). Never attempts unverified automatic Bahr detection from the same reading it validates (no circularity) and never forces free verse into classical metre.

## 2. Synthetic Feasibility Check (`R7`, offline, ₹0.00)
- Target metre: `mutaqarib_musamman_salim` (`=--=--=--=--`, 12 syllables).
- Base sequence: `=--=--=--=-` (11 syllables).
  - `estimate_weights_with_izafat(base, has_izafat=True)` → `=--=--=--=-=` (distance `1`, `incompatible` — illustrates Izāfat adds one short syllable `=`, shifting line end weight).
  - `estimate_weights_with_izafat(base, has_izafat=False)` → `=--=--=--=-` (distance `1`, `incompatible`).
  - Missing explicit Bahr (`target_bahr=None`) → `status="unsupported"`, `reason="no_explicit_bahr_supplied"`.
- Equal-weight negative case verified in `backend/tests/test_m6_linguistics.py`: readings with identical syllable weights (e.g., short vowel alternations `a`/`i`/`u`) cannot be separated by prosody.

## 3. Recommendation
Keep prosody strictly as an **optional P2 validation check** when the user or gold annotation explicitly supplies a verified Bahr and syllable weights. Do **not** make automatic Taqti a P0 blocker for M7/M8.
