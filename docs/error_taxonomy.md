# Error Taxonomy (E01–E20)

Defined in `evaluation/schemas/evaluation.py` (`ErrorCategory`). Multiple categories may apply to a single sample. Categories requiring unavailable token-level gold annotations are never inferred speculatively.

| Code | Name | Detectable in M3? |
| --- | --- | --- |
| `E01` | Missing short vowel | Requires token-level gold |
| `E02` | Incorrect short vowel | Requires token-level gold |
| `E03` | Incorrect vowel length | Requires token-level gold |
| `E04` | Incorrect nasalisation | Yes (Roman `ñ` preservation) |
| `E05` | Missing Izāfat | Yes (source-aligned `IZAFAT` miss) |
| `E06` | False Izāfat insertion | Yes (source-aligned spurious `IZAFAT`) |
| `E07` | Incorrect compound boundary | Yes (source-aligned `COMPOUND` error) |
| `E08` | Incorrect Atf | Yes (source-aligned `ATF` error) |
| `E09` | Nuqta loss | Yes (Devanagari `U+093C` count drop) |
| `E10` | Consonant confusion | Requires token-level gold |
| `E11` | Retroflex confusion | Requires token-level gold |
| `E12` | Roman diacritic loss | Yes (preserved diacritic multiset) |
| `E13` | Script leakage | Yes (Perso-Arabic in Deva/Roman; Deva in Roman) |
| `E14` | Missing token | Yes (bag-of-words diff) |
| `E15` | Hallucinated token | Yes (bag-of-words diff) |
| `E16` | Word-order corruption | Yes (same multiset, different order) |
| `E17` | Misra corruption | Yes (line-count mismatch) |
| `E18` | Unresolved pronunciation | Yes (`ABSTAINED` outcome) |
| `E19` | Editorial convention difference | Tracked via opt-in equivalence delta |
| `E20` | Ambiguous or disputed reference | Yes (`DISPUTED` gold status) |
