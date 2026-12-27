# M9.6-D3 — Linguistic Memory Refinement & Retrieval Baselines

> **Privacy & Status Notice**: Offline only (`₹0.00` API spend). Zero private verses reproduced. Production retrieval remains **disabled**. All review queue rows remain `human_decision=Pending`, `api_permitted=false`, `provisional=true`. **Retrieval coverage ≠ linguistic accuracy.**

## 1. Workbook & Duplicate Audit

- **`data/private/Harf71.xlsx`**: Verified on disk (`71` total: `Word gaps: 25`, `Pronunciation: 24`, `Izafat: 22`; `71/71` `Pending`, `API allowed: False`).
- **`data/private/Harf104.xlsx`**: **Not present on disk at `data/private/Harf104.xlsx`.** Structural and duplicate spot-checks ran honestly against the matching `104`-row `data/private/harf_memory_v1/discovery_review_queue.tsv` generated in M9.6-D2 (saved in private `data/private/harf_memory_v2/review_audit.json`).
- **Independently verified structural findings in the `104`-row queue**:
  - **Ranks `41`, `43`, `44`, `45`**: **CONFIRMED duplicates** of existing `(line_id, slot)` entries in `Harf71.xlsx` (all `اسے`, missed in D2 because D2 only checked `examples.jsonl` contexts rather than all `71` workbook rows including excluded/Pending ones!).
  - **Rank `86`**: **CONFIRMED `2:1` alignment transition** — must NOT be classified as a negative `SPACE` Izāfat example!
  - **Rank `91`**: **CONFIRMED `atf_fold` transition** (`head = و`) — must be excluded from negative `SPACE` candidates!
  - **Ranks `49`–`54`**: All `6` are standalone `exact_gar = true` tokens (`rank 53` carries an `IZAFAT` connector). Distinguishing conditional `gar` vs verbal `gir` vs agentive `-gar` requires contextual human review (not auto-labelled).
  - **Rank `24` (`کیا`) & Rank `61` (`حلقہ`)**: Clean `1:1` alignments (`rank 61` has `IZAFAT` in both scripts); semantic reading checks require human review of the actual `Harf104.xlsx` workbook once placed on disk.

## 2. Repaired Discovery Queue v2 (`data/private/harf_memory_v2/discovery_review_queue_v2.tsv`)

Built strictly from `example_bank` using canonical duplicate exclusion against **all `71` `Harf71.xlsx` rows**, rejecting non-`1:1` transitions (`2:1`, `1:2`, `atf_fold`), cross-script disagreements, `COMPOUND`/`ATF`/`INTERNAL_*`, standalone `و`, and `ہائے`:

| Primary Stratum | Available Pool | Quota | Selected | Shortfall |
| --- | ---: | ---: | ---: | ---: |
| `ordinary_implicit_izafat` | `148` | `40` | **`40`** | `0` |
| `chained_izafat` | `50` | `15` | **`15`** | `0` |
| `difficult_negative_izafat` | `472` | `25` | **`25`** | `0` |
| `izafat_before_postposition` | `95` | `10` | **`10`** | `0` |
| `compound_vs_izafat_contrast` | `146` | `10` | **`10`** | `0` |
| **Total** | **`911`** | **`100`** | **`100`** | **`0`** |

Diversity: **`53` distinct poems**, **`100` distinct lexical heads** (`1` head per decision!), **`0` overlaps with `Harf71.xlsx`** (`45` overlapping slots explicitly excluded).

## 3. Random vs Grammatical Retrieval Comparison (`R0`–`R5`, `22` Queries)

Strict identical leakage guards across all 6 modes (same-poem + duplicate-cluster + `example_bank` + `api_permitted=False` + window-copy exclusion):

| Mode | Coverage | Balanced | Leaks (poem/cl/copy) | Avg Poems / Heads | POS Compat | Postp Compat | Morph Compat | Exp Compat | Latency (ms) |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **`R0_random`** *(seed=42)* | `22/22` | `22/22` | `0 / 0 / 0` | `3.59` / `3.77` | `63.6%` | `63.6%` | `100.0%` | `100.0%` | `4.73` |
| **`R1_exact_head`** | `0/22` | `0/22` | `0 / 0 / 0` | `0.00` / `0.00` | `0.0%` | `0.0%` | `0.0%` | `0.0%` | `2.13` |
| **`R2_gram_no_lex`** | `22/22` | `22/22` | `0 / 0 / 0` | `4.00` / `4.00` | `71.6%` | **`95.5%`** | `100.0%` | `100.0%` | `34.06` |
| **`R3_gram_full`** | `22/22` | `22/22` | `0 / 0 / 0` | `4.00` / `4.00` | **`81.8%`** | `89.8%` | `100.0%` | `100.0%` | `44.13` |
| **`R4_postp_boost`** | `22/22` | `22/22` | `0 / 0 / 0` | `3.32` / `3.32` | `76.1%` | **`95.5%`** | `100.0%` | `100.0%` | `27.41` |
| **`R5_morph_compat`** | `22/22` | `22/22` | `0 / 0 / 0` | `3.27` / `3.36` | **`81.8%`** | `90.9%` | `100.0%` | `100.0%` | `25.95` |

**Key takeaway**: Every grammatical mode (`R2`–`R5`) clearly outperforms **`R0_random`** on both POS compatibility (`+8.0` to **`+18.2` pts**) and following-postposition compatibility (`+26.2` to **`+31.9` pts**) with `0` leaks. However, `morph_compat` (`100%`) and `explicit_compat` (`100%`) reflect low variance inside the `22`-example pool itself, so **end-to-end transliteration accuracy ablation** on the `100`-item v2 queue (once human-approved) is required before enabling production retrieval.
