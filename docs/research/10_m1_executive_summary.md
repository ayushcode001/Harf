# 10 — M1 Executive Summary

## 1. Top Discoveries
1. **Sarvam's `/transliterate` does not support `ur-IN`**, and M0's raw `sarvam-105b` smoke test mixed Nastaliq into the Devanagari field while outputting `janbish` instead of `jumbish` — proving Harf cannot be a thin LLM wrapper.
2. **Real open lexical resources exist** — notably `qmmughal/urdu-open-lexicon` (~190k rows, reported `CC BY-SA 4.0`, verify card before ingest), Kaikki.org Urdu Wiktionary (`CC BY-SA 4.0`), and CLE's `UrduPhoneticInventory` (`CISAMPA`/IPA) — eliminating manual bulk entry.
3. **Strong prior-art validation**: Malik et al. (2008) validates a shared intermediate representation; Asghari et al. (2014) validates treating Izāfat as grammatical boundary classification; Zabar Mini (2026) confirms lexical priors strongly lift Urdu short-vowel restoration.
4. **Copyleft warning on prosody**: `tariquesani/aruuz-nigar` is **GPL-3.0** and `sayedzeeshan/Aruuz` is **GPL-2.0**. Do not vendor code directly unless adopting GPL; use a tiny clean-room matcher if pursuing optional P2 `E8`.
5. **Budget is comfortable**: Estimated selective-routing cost is **~₹0.018 / sher** ex-GST (500 shers ≈ ₹9; 1,000 shers ≈ ₹18) against our 1,100-credit ceiling.

## 2. Novelty & Differentiation Assessment

| Candidate Contribution | Classification | Judge-Facing Value |
| --- | --- | --- |
| **Joint vowel + implicit Izāfat + compound/Atf boundary reconstruction** | Potentially underexplored combination (for Urdu poetry) | **Top demonstrable differentiator** |
| **Shared source-aligned IR → deterministic Devanagari & Roman renderers** | Established technique (UIT, Malik 2008) adapted to Urdu poetry | **Top engineering differentiator** (zero cross-script drift, zero script mixing) |
| **Source-aligned uncertainty & human-correctable alternatives** | Established technique adapted to Urdu poetry | High reader trust |
| **Cost-sensitive selective routing (105B + conditional Prism / Token Factory)** | Established engineering pattern | Strong hackathon systems craft |
| **Bahr-assisted disambiguation (`E8`)** | Established arooz + adapted constraint idea | High research upside (keep P2/experimental!) |
| **Ghazal-level phonological context (`E9`)** | Potentially underexplored | Defer to P2/future |
| **HarfBench (30–50 shers)** | Small pilot benchmark | Useful & honest, not a claim of large-scale SOTA |

## 3. Build vs Defer vs Abandon

- **Build (MVP, M2–M7)**:
  - Lossless Unicode normaliser preserving combining marks & offsets.
  - Compact, provenance-tagged lexical candidate generator (from verified open lexicon + high-leverage classical seed entries).
  - Explicit 5-class boundary schema (`SPACE`, `COMPOUND`, `IZAFAT`, `ATF`, `UNRESOLVED`).
  - `sarvam-105b` JSON-schema contextual selector (`reasoning_effort="none"` default) with strict structural validator.
  - Shared source-aligned IR + deterministic Devanagari & Roman renderers + ambiguity reporting.
  - HarfBench (30–50 human-reviewed shers, split by poem) + ablations E0–E5.
- **Defer (Conditional / P1–P2)**:
  - `sarvam-prism` (`E6`) and Token Factory `deepseekv4.1-flash-1017` verification (`E7`) — run after E5 baseline works.
  - Clean-room Mode-A *bahr* matcher (`E8`), ghazal-level *bahr* voting (`E9`), Sarvam Document AI Nastaliq OCR feasibility.
  - Weighted scoring `(w1..w5)` until dev data suffices to calibrate weights honestly.
- **Abandon**:
  - Standalone `/transliterate` (no `ur-IN`).
  - Raw free-form LLM transliteration as final output.
  - Scraping Rekhta / Platts / protected corpora or bundling non-commercial `humair-m` G2P data without permission.
  - Downloading large local model weights (`lafzyn`), adding Redis/Celery/Docker/vector DBs, or vendoring GPL-3.0 `aruuz-nigar` code.

## 4. M2 Implementation Prerequisites
1. Inspect a small sample and exact licence/provenance card of `qmmughal/urdu-open-lexicon` and `kaikki.org` Urdu before integrating.
2. Lock Harf's **formal spelling conventions** in `docs/linguistic_specification.md` (Roman `.` markers, Devanagari *chandrabindu* vs *anusvāra*, silent-*he* Izāfat, Arabic `ال`).
3. Finalise the Pydantic v2 **shared pronunciation IR & boundary enum schema** (without building full M5 inference yet).
4. Cross-check phoneme inventory against CLE `UrduPhoneticInventory`.
