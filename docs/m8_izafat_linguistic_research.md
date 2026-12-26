# M8.1 — Izāfat Linguistic Research & Engineering Hypotheses

This note separates **established Urdu/Persian grammatical rules** (grounded in verified references) from **engineering hypotheses** tested empirically in M8 (`I0`–`I9`).

## 1. Verified References
1. **Columbia University Urdu Section Handout — *Izafat*** ([izafat.pdf](https://www.columbia.edu/~mk2580/urdu_section/handouts/izafat.pdf)): Covers consonant-final *zer* (`ِ`), silent-*he* (`ہ`/`ه`) with superscript *hamza* (`ـۂ`/`ـهٔ`), noun-noun / noun-adjective linkage, and restriction of Izāfat to Perso-Arabic constructions.
2. **Rekhta Dictionary — *Hamza-e-Izafat*** ([rekhtadictionary.com](https://www.rekhtadictionary.com/)): Documents `ہمزہِ اضافت` on silent-*he* (`غنچۂ آرزو`, `پاجامۂ رنگ`) and vowel-final forms (`ہائے`, `صدائے`, `بوئے`).
3. **Rekhta Urdu Dictionary / Reference — *Persian plural `-hā`*** ([rekhta.org](https://www.rekhta.org/)): Documents inanimate Persian plural suffix `-hā` (`ہا`) combining with Izāfat to yield **`ہائے` (`-hā-e-` / `-हा-ए-`)**, e.g. `نغمہ ہائے شوق`, `شکوہ ہائے دل`, `نامہ ہائے`.
4. **Wikipedia — *Ezāfe*** ([en.wikipedia.org/wiki/Ezafe](https://en.wikipedia.org/wiki/Ezafe)): Summarises the unstressed enclitic vowel linking head noun to following modifier/possessor, vowel-final glide insertion (`-ye`), and recursive chaining.
5. **CLE Urdu Phonetic Inventory** ([cle.org.pk](https://www.cle.org.pk/software/ling_resources/UrduPhoneticInventory.htm)) & project spec ([docs/linguistic_specification.md](linguistic_specification.md)).

## 2. Established Linguistic Rules

| Phenomenon | Orthographic Evidence | Target Rendering | Critical Negative / Exception |
| --- | --- | --- | --- |
| **Consonant-final explicit Izāfat** | Word-final kasra / zer (`U+0650`), e.g. `نورِ چشم` | `-e-` / `-ए-` | Word-internal kasra (`کِتاب` → `kitāb`) is **not** Izāfat. |
| **Silent-*he* explicit Izāfat** | Word-final `ۂ` (`U+06C2`), `ۂ` (`U+06C1 U+0654`), or `هٔ` (`U+0647 U+0654`) | `-e-` / `-ए-` | Non-final hamza or internal silent-*he* is not Izāfat. |
| **Vowel-final `ا`/`و` + Izāfat** | Word-final `ائے` (`U+0626 U+06D2`), `وئے`, `ۓ` (`U+06D3`), e.g. `صدائے دل`, `بوئے گل` | `-e-` / `-ए-` (or `-ye-` by lexical convention) | **False-positive trap**: Urdu verbs/nouns ending in `ئے` (`آئے`, `گئے`, `لائے`, `کھائے`, `پائے`, `چائے`, `جائے`) are **not** Izāfat! |
| **Persian plural + Izāfat (`ہائے`)** | `ہائے` following a Persian/Arabic noun or infinitive and preceding a modifier/possessor (`نغمہ ہائے شوق`, `خمیدن ہائے چنگ`) | `-hā-e-` / `-हा-ए-` | **False-positive trap**: Standalone interjection `ہائے` ("alas!", e.g. `ہائے رے قسمت`, `ہائے میں مر گیا`, line-initial `ہائے!`) is **not** plural Izāfat. |
| **Chained / nested Izāfat** | Recursive head-modifier sequences (`آہنگِ شوقِ یار`, `نورِ چشمِ دل`) | Multiple `-e-` / `-ए-` links | Do **not** assume every 3-noun sequence forms a full chain; check syntactic verb/postposition attachment. |
| **Izāfat + Atf** | Standalone `و` coordinating nouns inside or alongside an Izāfat head (`سامانِ عیش و جاہ`) | `-e-` and `-o-` / `-ए-` and `-ओ-` | Only standalone written `و` creates Atf (never attached `و` inside `دلوں`/`خوب`). |
| **Izāfat + Urdu postposition** | An Izāfat NP *can* legitimately precede `کا/کی/کے/کو/میں/سے/پر/نے` (`دردِ دل کی`, `شامِ غم میں`), **whereas** the postposition itself never takes *preceding* Izāfat (`درد-ای-کی` ✗). | `NP-e-head kī` | **Do not** forbid Izāfat anywhere in a clause containing `کی`! Only the boundary *immediately before* a postposition/auxiliary blocks implicit Izāfat. |
| **Compounds vs. Izāfat** | Fixed Persian compounds (`خوں شدن`, `دل شاد`, `خوش حال`) bind tightly without `-e-` | `-` / `-` | A compound may itself take trailing Izāfat (`خوں شدن-ए-दिल`). |
| **Classical poetic inversion** | Poetic word order moves verbs, modifiers, or `کی/نے` away from prose position | Preserve exact original order | Never reorder or paraphrase the output poem itself; prose order is only an *internal* disambiguation cue. |
| **Prosody (metre)** | Explicit Izāfat adds a short enclitic syllable (`=`, occasionally stretched in poetic licence) | Optional P2 validation | Cannot distinguish equal-weight alternatives; never invent a Bahr. |

## 3. Engineering Hypotheses Tested in M8 (`I0`–`I9`)
- **H1 (Explicit Unicode normalization)**: Checking word-final `U+0650`, `U+06C2`, `U+06C1 U+0654`, and `U+0647 U+0654` (NFC/NFD-safe, rejecting internal marks) achieves ~100% explicit Izāfat preservation.
- **H2 (Persian `ہائے` contextual disambiguation)**: Treating `Noun/Infinitive + ہائے + Noun` as a bounded multi-token plural-Izāfat construction (`-hā-e-` / `-हा-ए-`) while excluding interjection positions (`ہائے` line-initial, before `رے`/`!`/pronoun) recovers `ہائے` without breaking interjections.
- **H3 (Joint phrase-level selection)**: Selecting among complete 3-token phrase phrasings (`A B C`, `A-e-B C`, `A B-e-C`, `A-e-B-e-C`, compound/Atf variants) beats independent pairwise boundary classification on chained Izāfat and false-positive control (`تدبیر وحشت کی` vs `تद्बीर-ए-वह्शत की`).
- **H4 (Internal prose-paraphrase hypothesis)**: Asking the selector to consider ordinary Urdu prose attachment *internally* (returning only compact candidate IDs, never outputting a paraphrase) reduces false-positive Izāfat on inverted poetic constructions.
- **H5 (Selective second-pass verification)**: A batched verification pass triggered only on remaining `IZAFAT`/ambiguous boundaries may improve precision without running an extra call per boundary.
