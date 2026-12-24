---
name: urdu-linguistics
description: >-
  Guides Urdu phonology, classical poetic pronunciation, implicit vowel recovery,
  Izāfat vs compound boundaries, Persian/Arabic constructions, and handling of
  ambiguous readings in Harf. Activate when designing rules, prompts, lexicons,
  annotations, or reviewing transliteration outputs.
---

# Urdu Linguistics Guidelines for Harf

## Core Invariant
Transliterate — never translate. Preserve original vocabulary, classical
pronunciations, word order, and misra/sher boundaries.

## Key Linguistic Phenomena to Account For
1. **Explicit & implicit Izāfat** (`-e-` / `-ए-`) and **nested Izāfat** chains.
2. **Boundary taxonomy** (do not assume every adjacent noun requires Izāfat):
   - Ordinary space
   - Compound hyphen (e.g., `خوں شدن` → `ḳhūñ-shudan` / `ख़ूँ-शुदन`)
   - Izāfat connector (e.g., `جنبش لب` → `jumbish-e-lab` / `जुम्बिश-ए-लब`)
   - Waw-e-Atf construction
   - Unresolved / ambiguous boundary
3. **Short vowels** (Zabar, Zer, Pesh) and **long vowels** (`ā`, `ī`, `ū`).
4. **Nasalisation / Noon Ghunna** (`ñ` / चंद्रबिंदु or anusvāra per spec).
5. **Nuqta consonants** (क़, ख़, ग़, ज़, फ़ and Roman counterparts such as `ḳh`).
6. **Persian compounds, Arabic-origin words, Hamza, Tashdid, aspirates**.
7. **Classical poetic pronunciations**, contractions/expansions, and word-internal
   markers (e.g., `vaj.h`, `ā.īne` in the initial Rekhta-inspired convention).
8. **RTL / LTR handling**: keep Urdu input intact in logical Unicode order.

## Epistemic Discipline
- When multiple valid poetic readings exist, preserve alternatives and mark
  uncertainty instead of fabricating confidence.
- Never claim linguistic correctness from a single phrase or unverified model output.
- Formalise project spelling conventions in `docs/linguistic_specification.md`
  during M2 using reliable linguistic references.
