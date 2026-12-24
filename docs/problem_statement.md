# Official Problem Statement

> A significant barrier to reading Urdu literature is the unfamiliarity of many readers with the Nastaliq script, despite their understanding of spoken Urdu. Conventional character-level transliteration often fails to recover implicit vowels, Izāfat, nasalisation and classical poetic pronunciations, compromising the original reading experience.
>
> Harf addresses this through a context-aware transliteration engine that converts Urdu poetry into Devanagari and Roman Urdu while preserving its phonetic, linguistic and poetic integrity. It enables readers to independently explore classical Urdu literature in scripts they already understand.

## Core Objective

Build a context-aware Urdu poetry transliteration engine:

- **Input**: Unicode Urdu poetry in the Perso-Arabic script (initially one complete sher of two misras; later multiple couplets / ghazals).
- **Output**:
  1. Devanagari transliteration.
  2. Roman Urdu with pronunciation-preserving diacritics.
  3. Original Urdu retained unchanged.

The system must **never translate** Urdu into Hindi or English. It preserves language, vocabulary, classical pronunciation, poetic expressions, word order, and verse boundaries.

## Scope Control

| Priority | Features |
| --- | --- |
| **P0 (Mandatory)** | Urdu input, Devanagari + Roman Urdu output, vowel & Izāfat restoration, linguistic fidelity, original text preservation, reproducible evaluation, minimal web UI, secure Sarvam API integration. |
| **P1 (Post-core)** | Ambiguity highlighting, alternative candidate readings, manual correction, multiple couplets, independent model comparison, linguistic error analysis. |
| **P2 (Optional research)** | Bahr-aware pronunciation ranking, Taqti-assisted disambiguation, limited Nastaliq OCR feasibility testing. |
| **Future (Out of scope)** | Complete Dīwān/Kulliyāt processing, PDF ingestion, searchable archives, EPUB/PDF export, audio recitation. |
