# M9.6-D2 — Linguistic Memory Prototype Integration & Audit

> **Privacy & Status Notice**: Strictly offline (`₹0.00` API spend). Zero private verses, poem excerpts, or workbook rows are reproduced here. All source files, `data/private/Harf71.xlsx`, `data/private/rekhta_review/`, `data/private/rekhta_analysis/`, and `local_cache/lexicon.sqlite3` remain unmodified. `data/private/Harf_Reference/scan_04.png` was never accessed. **No production retrieval, prompt change, model training, or approval promotion was performed.**

## 1. Folder, Workbook & Gitignore Verification

- **Prototype files inspected**:
  - `scripts/harf_memory/harf_memory.py` (`205` lines)
  - `scripts/harf_memory/test_memory.py` (`36` lines; `10/10` synthetic unit tests passing in `0.004s`)
  - `scripts/harf_memory/results.json` (`23` lines)
  - `scripts/harf_memory/README.md` (`24` lines)
- **Workbook filename discrepancy**: The prototype CLI defaults to `data/private/Harf_AI_Review.xlsx`, which does **not** exist in the workspace. The actual 71-decision workbook present is **`data/private/Harf71.xlsx`** (SHA-256 `29FCB71A99CE9120DF5070E4E38642669C1F04655E09F2F583BD0AED974A8804`). Executed read-only via `--workbook data/private/Harf71.xlsx` without renaming or altering the original file.
- **Gitignore protection verified** (`git check-ignore -v`):
  - `.gitignore:36:data/private/` ignores `Harf_AI_Review.xlsx`, `Harf71.xlsx`, `harf_memory_v1/`, `rekhta_review/`, and `rekhta_analysis/`.
- **Workbook decision counts** (AI assessments remain strictly distinct from human approval):

| Sheet | Total Rows | Human `Decision` | `API allowed` | `AI assessment` Breakdown |
| --- | ---: | --- | --- | --- |
| `Word gaps` | `25` | `Pending`: `25` | `False`: `25` | `Supported`: `23`, `Check context`: `2` |
| `Pronunciation` | `24` | `Pending`: `24` | `False`: `24` | `Supported`: `20`, `Check context`: `4` |
| `Izafat` | `22` | `Pending`: `22` | `False`: `22` | `Supported` (`Izāfat`): `11`, `Basic negative` (`Space?`): `9`, `Priority negative` (`Space?`): `2` |
| **Total** | **`71`** | **`Pending`: `71`** | **`False`: `71`** | `65` eligible (`6` excluded as `Check context`) |

## 2. Static Code Audit of `scripts/harf_memory/harf_memory.py`

1. **Network & credential safety**: **PASS**. Uses stdlib + lazy `openpyxl` only; zero HTTP/SDK/subprocess calls, zero credential references.
2. **Safe file writes**: **PASS**. Resolves output path strictly inside `data/private/`, creates fresh dir (`exist_ok=False`), and uses exclusive file creation (`"x"`). Opens workbook `read_only=True, data_only=True`.
3. **Fail-closed API guard**: **PASS**. Checks `api_permitted is False` strictly (rejects `True`, `None`, `"false"`).
4. **Key findings & limitations to address before production**:
   - **Default CLI path mismatch**: defaults to `Harf_AI_Review.xlsx` instead of `Harf71.xlsx`.
   - **No duplicate-poem cluster exclusion**: `retrieve()` filters `x["poem"] == poem` and local 5-token window similarity (`>= 0.90`), but does **not** accept whole-poem exact/near-duplicate cluster IDs.
   - **Hard exact-head requirement**: `x["head"] != target[0]` forces `0/22` boundary contrast hits when every head appears in only one poem.
   - **Diacritic stripping in `key()`**: maps `ۂ → ہ` and keeps Unicode `L` letters only (appropriate for base-word grouping; raw NFC `Context` keeps marks intact, so boundary feature extraction must always read raw `Context`, never `key()`).
   - **Fragile substring check on `Word gaps`**: `f"{roman} · {deva} (" in row["Observed Roman and Devanagari"]` could theoretically match a shorter reading inside a longer one if not delimited.
   - **No `Pending` → production promotion guard**: `human in ("Pending", "Accept")` is acceptable strictly for *offline* prototyping; production external inference **must** require `human == "Accept"` AND `api_permitted is True`.
   - **Formatting**: prototype script is condensed and not `ruff format`-compliant (left unmodified to preserve original external artifact).

## 3. Independently Reproduced Results (`data/private/harf_memory_v1/`)

Executed offline via `uv run --offline --no-project --with openpyxl python scripts/harf_memory/harf_memory.py --workbook data/private/Harf71.xlsx --save data/private/harf_memory_v1`.

Generated files verified: `lexicon.jsonl` (`23` rows, `28,813 B`), `examples.jsonl` (`42` rows, `16,363 B`), `gaps.jsonl` (`22` rows, `2,227 B`), `audit.json` (`498 B`).

| Metric | Expected | Reproduced | Match |
| --- | ---: | ---: | --- |
| Provisional lexical forms | `23` | `23` | Exact |
| Observed lexical readings | `24` | `24` | Exact |
| Excluded review decisions | `6` | `6` (`Word gaps`: `2`, `Pronunciation`: `4`) | Exact |
| Pronunciation examples (`5` heads) | `20` | `20` | Exact |
| Boundary examples (`11` heads) | `22` | `22` | Exact |
| Pronunciation queries with contrast | `20/20` | `20/20` (`0` abstentions, `20` ref label present) | Exact |
| Boundary queries with contrast | `0/22` | `0/22` (`22` abstentions) | Exact |
| Labels needing ≥ 2 independent poems | `22` | `22` | Exact |

## 4. Production Candidate Coverage Audit (Read-Only `L1`/`L2` SQLite)

Checked against `local_cache/lexicon.sqlite3` (`?mode=ro`, `lex_entries` levels `L1`/`L2` only; `l3_fallback_cache` never queried):

| Artifact | Result | Engineering Interpretation |
| --- | --- | --- |
| **Pronunciation examples (`20`)** | **`16/20` `present_exact_both`** (`تو`, `میں`, `کیا`, `ہوا`) | Existing errors on these 4 high-frequency homographs are **contextual selection errors**, not missing dictionary entries. |
| **Pronunciation examples (`کھلا`, `4`)** | **`4/20` `present_roman_only_deva_diff`** | Both `khilā` and `khulā` **exist** in `L2 Tier B` — with **empty `devanagari` (`""`)**. Filling missing Devanagari for Tier B entries fixes this without adding new lemmas! |
| **Lexical gap forms (`23` / `24` readings)** | **`23/23` forms (`24/24` readings) missing** | Genuinely absent from production `L1`/`L2` SQLite (true dictionary coverage gaps). |

## 5. Leakage & Partition Audit

- Distinct poems in `examples.jsonl`: **`22`** — **`0`** in `dev`, **`0`** in `held_out_eval`, **`0`** outside `example_bank`.
- Cross-split duplicate poem clusters (from M9.6-D1 union-find over exact + Jaccard ≥ 0.50 pairs): **`0`**.
- Prototype word retrieval (`20` queries): **`0`** same-cluster hits, **`0`** retrieved windows with `SequenceMatcher` ratio ≥ `0.75`.
- Flags preserved across `42/42` examples: `api_permitted = False`, `provisional = True`, `human = "Pending"`.
