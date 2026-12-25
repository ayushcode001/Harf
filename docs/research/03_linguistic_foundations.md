# 03 — Urdu Linguistic Foundations

*Distinguishes universal linguistic facts (U), common scholarly/literary conventions (C), project-specific editorial choices (E), and unresolved M2 questions (Q).*

## 1. Authoritative Development Example Analysis

Source: [dev_sher.json](../../data/fixtures/dev_sher.json) (verbatim development reference, never held-out):

- **Urdu**: `کیا وجہ کہیں خوں شدن دل کی پیارے` / `دیکھو تو ہو آئینے میں تم جنبش لب کو`
- **Devanagari**: `क्या वजह कहें ख़ूँ-शुदन-ए-दिल की पियारे` / `देखो तो हो आईने में तुम जुम्बिश-ए-लब को`
- **Roman**: `kyā vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre` / `dekho to ho ā.īne meñ tum jumbish-e-lab ko`

Key phenomena packed into just two lines:
- **Short vowel recovery**: `جنبش` → `jumbish` / `जुम्बिश` (implicit *pesh* on `ج`, *zer* on `ب`, nasal assimilation `n+b → mb` in Devanagari **vs** `n`/`m` in Roman `jumbish`).
- **Compound hyphen + Izāfat chain**: `خوں شدن دل` → `ḳhūñ-shudan-e-dil` / `ख़ूँ-शुदन-ए-दिल` (`خوں-شدن` is a **compound**, while `شدنِ دل` takes **Izāfat**).
- **Implicit Izāfat**: `جنبش لب` → `jumbish-e-lab` / `जुम्बिश-ए-लब` (no written *zer* in standard Urdu!).
- **Word-internal separation markers**: `vaj.h` (`وجہ`, preventing `jh` digraph misreading as aspirated `झ`), `ā.īne` (`آئینے`, marking vowel hiatus / *hamza*).
- **Poetic expansion**: `پیارے` → `piyāre` / `पियारे` (epenthetic `-i-` rather than consonant cluster `pyāre`).
- **Noon Ghunna**: `کہیں` (`kaheñ`/`कहें`), `میں` (`meñ`/`में`), `خوں` (`ḳhūñ`/`ख़ूँ`).
- **Nuqta**: `خوں` (`ḳh`/`ख़`).

## 2. Core Phenomena Matrix

| Phenomenon | Example (Urdu → Deva / Roman) | Explicit in Script? | Deterministic Enough? | Context Required? | Failure Mode | Recommended Treatment | Status |
| --- | --- | :---: | :---: | :---: | --- | --- | :---: |
| **Short vowels** (*zabar, zer, pesh*) | `جنبش` → `जुम्बिश` / `jumbish` | No (usually omitted) | No | Yes (homographs) | Defaulting every vowel to `a` (`janbish`) | Lexicon candidates + contextual selection | U |
| **Long vowels** (`ā, ī, ū, e, o, ai, au`) | `آئینے` → `आईने` / `ā.īne` | Partially (`و`/`ی` ambiguous) | Partial | Yes | `ī/e` and `ū/o/au` confusion | Context + lexicon + vowel hiatus rules | U |
| **Noon Ghunna** (nasalisation) | `خوں` → `ख़ूँ` / `ḳhūñ` | Often word-final `ں`; medial `ن` ambiguous | Word-final yes; medial no | Medial yes | Dropping `ñ` or adding hard `n` | Deterministic for `ں` (`U+06BA`); contextual for medial `ن` | U |
| **Nuqta consonants** | `خ`→`ख़`/`ḳh`, `ق`→`क़`/`q`, `غ`→`ग़`/`ġh`, `ز`→`ज़`/`z`, `ف`→`फ़`/`f` | Yes (distinct base letters) | Yes (mostly) | Rare | Losing nuqta (`ख` vs `ख़`) | Deterministic letter mapping preserving nuqta | U/C |
| **Aspirates & retroflex** | `دیکھو`→`देखो`/`dekho`, `وجہ`→`वजह`/`vaj.h` | Yes (`ھ`, `ٹ`, `ڈ`, `ڑ`) | Yes | No | Roman digraph collision (`j`+`h` vs `jh`) | Emit dot separator (`vaj.h`) when `j`+`h` are separate phonemes | E |
| **Hamza & vowel hiatus** | `آئینے` → `आईने` / `ā.īne` | Usually (`ئ`, `ؤ`, `ء`) | Mostly | Rare | Merging vowels into diphthong | Mark hiatus (`ā.īne`) in Roman; vowel letter in Devanagari | E |
| **Tashdid (gemination)** | `مُحبّت` → `मोहब्बत` / `mohabbat` | Usually omitted | No | Lexical | Missing doubled consonant | Store gemination explicitly in lexicon / IR | U |
| **Explicit Izāfat** | `جنبشِ لب` → `जुम्बिश-ए-लब` / `jumbish-e-lab` | Yes (`U+0650` kasra or `ۂ`/`ء`) | Yes | Rare | Stripping combining marks during normalisation | Preserve `U+0650`, `U+06C2`, `U+0654` as hard evidence | U |
| **Implicit Izāfat** | `جنبش لب` → `जुम्बिश-ए-लब` / `jumbish-e-lab` | **No** | No | **Yes** (syntax + etymology) | Missing `-e-` or false `-e-` between Hindi/Urdu nouns | Dedicated boundary classifier (`SPACE` vs `IZAFAT` vs `COMPOUND` vs `ATF`) | U |
| **Nested Izāfat / compound+Izāfat** | `خوں شدن دل` → `ख़ूँ-शुदन-ए-दिल` / `ḳhūñ-shudan-e-dil` | **No** | No | **Yes** | Treating all hyphens identically | Distinguish `COMPOUND` from `IZAFAT` at every boundary slot | C/E |
| **Waw-e-Atf** | `شب و روز` → `शब-ओ-रोज़` / `shab-o-roz` | Written `و` (ambiguous with conjunction "and") | Partial | **Yes** | Rendering `aur`/`va` wrongly or missing hyphens | Classify standalone `و` as `ATF` (`-o-`) vs lexical `va`/`aur` | U/C |
| **Classical poetic contraction / expansion** | `پیارے` → `पियारे` / `piyāre` | Partially | No | Yes (metre helps) | Modernising classical pronunciation | Preserve poetic alternatives in IR; flag uncertainty | C/Q |

## 3. Open M2 Decisions (Editorial Conventions)
1. **Roman `j`+`h` and hiatus dot rules**: formalise when `.` is emitted (`vaj.h`, `ā.īne`) vs omitted.
2. **Devanagari nasalisation**: standardize *chandrabindu* (`ँ`) vs *anusvāra* (`ं`) rules for long vowels (`ख़ूँ`) vs short vowels (`जुम्बिश` vs `जुंबिश`).
3. **Silent `he` / Izāfat after vowel**: e.g., `-e-` vs `-ye-` after `ā`/`ū`/`ī` (common Rekhta vs Platts conventions).
4. **Arabic definite article `ال`** (sun/moon letter assimilation, e.g., `शम्स-उद-दीन` vs `शम्स-उल-दीन`).
5. **Devanagari short `e`/`o` representation** in words like `कि`/`के`/`कहें` and Persian loans (`ḳhud` / `ख़ुद` vs `ख़ोद`).
