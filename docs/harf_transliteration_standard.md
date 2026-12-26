# Harf Transliteration Standard v1.0 (Provisional)

*Status: **Provisional project convention** subject to owner review — not a claim of universal linguistic law. Style anchor: [dev_sher.json](../data/fixtures/dev_sher.json) (never silently altered).*

## 1. Roman Retroflexes
- **Canonical**: `ṭ`, `ḍ`, `ṛ`.
- `D`, `T`, `R` (and `Ḍ`, `Ṭ`, `Ṛ`) are recognised only as contextually approved alternative notations.
- **Never** globally lowercase Roman text; distinguish uppercase retroflex notation from ordinary sentence capitalisation.

## 2. Long Vowels
- **Canonical**: `ā`, `ī`, `ū`.
- `aa`, `ii`, `ū`/`uu` are treated as potential alternatives **only** under an explicitly approved lexical/phonemic equivalence flag (`allow_approved_double_vowel_equivalence`), never via blind global replacement.

## 3. Roman Consonant Distinctions
Preserve distinct representations for `ḳh`, `ġh`, `q`, `f`, `z`, `ṭ`, `ḍ`, `ṛ`, `ñ`. Do **not** automatically equate `kh` with `ḳh` or `gh` with `ġh` unless explicitly approved (`allow_kh_gh_nuqta_equivalence`).

## 4. Word-Internal Notation
Preserve `vaj.h`, `ā.īne`, and `ga.e`. Distinguish vowel hiatus, consonant cluster separation, editorial pronunciation markers, and ordinary sentence punctuation.

## 5. Nasalisation
Distinguish nasalised vowels from nasal consonants across scripts: chandrabindu (`ँ`), anusvāra (`ं`), explicit nasal consonants, Urdu Noon Ghunna (`ں`, `U+06BA`), and Roman `ñ`.

## 6. Connectors & Boundaries
| Boundary | Roman | Devanagari | Note |
| --- | :---: | :---: | --- |
| Izāfat (`IZAFAT`) | `-e-` | `-ए-` | Preserve written vs inferred evidence separately |
| Compound (`COMPOUND`) | `-` | `-` | No inserted Izāfat vowel |
| Waw-e-Atf (`ATF`) | `-o-` | `-ओ-` | Keep written `و` traceable to its own source span |
| Ordinary (`SPACE`) | ` ` | ` ` | Do not assume adjacent nouns take Izāfat |

## 7. Arabic-Origin Vocabulary
Prefer established Urdu pronunciations. Do not apply universal Arabic sun/moon assimilation rules without lexical evidence.

## 8. Takhallus (Poetic Pen Name)
Preserve the original Urdu source mark (`U+0614`). Provisional target display uses single quotes around a **confirmed** poetic pen name:
- `غالبؔ` → `'ग़ालिब'` / `'ġhālib'`
Never insert takhallus quotes solely because a token matches a known poet's name.

## 9. Source-Aware Roman Canonicalisation (M9.5)
Heterogeneous upstream dictionary Romanisations (Kaikki/Wiktionary ISO-like notation) are canonicalised idempotently in [roman_normalizer.py](../backend/app/linguistics/roman_normalizer.py) while preserving the raw upstream reading in provenance notes:
- `x` → `ḳh` (`xud` → `ḳhud`), `ś`/`š` → `sh` (`śor` → `shor`, `xuśī` → `ḳhushī`, `riśta` → `rishta`).
- Bare `ġ` (not followed by `h`) → `ġh`; bare `c` (not followed by `h`) → `ch` (`cāhtī` → `chāhtī`, preserving `ch`/`chh`).
- Single-codepoint nasalised vowels (`õ`, `ã`, `ũ`, `ẽ`, `ĩ`) → vowel + `ñ` (`āñkhõ` → `āñkhoñ`, `rūhõ` → `rūhoñ`).
- `ḥ` → `h`, velar `ṅ` before `g`/`k` → `n`, curly apostrophes normalised; stray leading/trailing ayn apostrophes dropped outside takhallus single quotes (`’umr` → `umr`, `tavaqqo'` → `tavaqqo`).
- **Devanagari schwa & aspirate rules**: Do-chashmi aspirate digraphs with stray intervening short vowels (`پِھِر` → `फिर`) merge cleanly; prevocalic `ی`/`و` glides (`بَیاں` → `बयाँ`) are not treated as diphthongs; medial sukun before native Urdu `-tā/-tī/-te` stems suppresses halant (`रहती`, `बोलती`, `चाहती`, `ठहरती`) while preserving genuine Perso-Arabic clusters (`फ़स्ल`, `हिज्र`, `उम्र`, `ज़ुल्फ़`, `इश्क़`).
- **Vowel-final Izāfat deduplication**: When a vowel-final token links via `IZAFAT`, trailing duplicate `e`/`ए` is stripped before emitting `-e-`/`-ए-` (`sadā-e-dil` / `सदा-ए-दिल`, never `sadāe-e-dil`).

## 10. Lexicon Quality Note (M3 Public Sample Check)
From public metadata & 5–6 representative entries (`دل`, `شب`, `خوش`, `جنبش`, `یقین`):
- `qmmughal/urdu-open-lexicon` (`CC BY-SA 4.0`) provides separate configs (`lexicon`, `diacritization`, `g2p`, `transliteration`, `etymology`), including homograph flags (`علم` → `عِلْم` vs `عَلَم`).
- `Kaikki.org` Urdu (`CC BY-SA 4.0` / GFDL) provides useful classical IPA (e.g., `/d͡ʒun.ˈbiʃ/` for `جنبش`) and etymology, **but mixes Romanisation conventions** (`śab`/`šab`, `xuś`/`xoś`, `jonbeš`), confirming Harf must render deterministically from a shared IR rather than copying dictionary Roman strings.
- *Sample limitation*: small public spot-check only (not bulk downloaded or integrated into runtime).
