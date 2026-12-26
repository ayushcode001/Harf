# Linguistic Specification & Editorial Policy (M2)

*Status: M2 specification paired with the source-aligned Pydantic v2 schema in [ir.py](../../backend/app/schemas/ir.py). Style anchor: public development fixture [dev_sher.json](../../data/fixtures/dev_sher.json). Private reference content (`data/private/Harf_Reference/`) is strictly excluded from Git and only referenced by ID/aggregate findings.*

## 1. Four-Layer Data Separation (Mandatory)

Harf keeps four distinct representations and never collapses one into another:

1. **Immutable Original Text (`raw_text` / `raw_surface`)** — exact UTF-8 logical-order Urdu input, untouched, including combining marks, explicit diacritics, hamza forms, punctuation, and line breaks.
2. **Normalised Lookup Key (`lookup_key`)** — derived form for lexicon matching (e.g., NFC/canonical Arabic-vs-Persian letter folding and optional stripping of *a'rab* strictly inside the lookup copy). Never replaces `raw_surface`.
3. **Phonemic Reading (`phonemic_reading` + `PhonemicFeatures`)** — structured pronunciation representation capturing short/long vowels, nasalisation, nuqta contrasts, gemination, aspiration, hamza/hiatus, and optional syllable weights.
4. **Target Orthography (`devanagari` / `roman`)** — deterministic script outputs rendered from the selected reading and editorial rules, with strict script-purity validation (zero Perso-Arabic leakage into Devanagari or Roman outputs).

## 2. Source-Offset Contract & Frontend UTF-16 Note

- All spans (`CodePointSpan`) are **zero-based, half-open Unicode code-point indices** `[start, end)` into the immutable `raw_text` of the containing `MisraIR` (matching Python 3 `str` indexing).
- Invariant: `raw_text[span.start:span.end] == token.raw_surface` (exact round-trip).
- **Frontend (JavaScript/TypeScript) handling**: JS `string.length` and `.slice(a, b)` index **UTF-16 code units**, not Unicode code points. Characters outside the BMP (e.g., `U+10000+` rare symbols/emoji) count as 1 code point in Python but 2 UTF-16 code units in JS. The future M7 frontend **must** slice spans via code-point helpers (e.g., `Array.from(rawText).slice(start, end).join('')` or a cached code-point → UTF-16 offset lookup table) rather than raw `.slice()`.

## 3. Preservation Rules (Never Silently Destroy)

1. **Significant Roman case**: Never globally lowercase Roman text. Capital letters can encode retroflex consonants in reference conventions (e.g., `D`/`T` or `Ḍ`/`Ṭ` as seen in `G02-C05`: `Dūbne`, `Duub`).
2. **Dots & apostrophes**: Preserve word-internal pronunciation markers (`vaj.h`, `ā.īne`) and apostrophes separately from sentence punctuation.
3. **Nasal markers**: Preserve Urdu Noon Ghunna (`U+06BA` `ں`) distinctly from `ن` (`U+0646`), and preserve Roman `ñ` / Devanagari chandrabindu (`ँ`) or anusvāra (`ं`).
4. **Explicit vowels & combining marks**: Never strip `U+064E` (zabar), `U+064F` (pesh), `U+0650` (zer/kasra), `U+0651` (tashdid), `U+0652` (sukun), or `U+0670` (superscript alef) from `raw_surface`. They count as `EXPLICIT_MARK` evidence.
5. **Hamza forms**: Preserve `U+0621` (`ء`), `U+0624` (`ؤ`), `U+0626` (`ئ`), `U+0654` (combining hamza above), and `U+06C2` (`ۂ` heh goal with hamza above, e.g., explicit Izāfat in `S09-C01-L1`).
6. **Takhallus marks**: Track poet pen-name markers (`is_takhallus`) without stripping combining mark `U+0614` (`ؔ`) from `raw_surface`.
7. **Punctuation**: Tokenise shared punctuation explicitly (`is_punctuation=True`) with its own source span so it stays aligned and is never dropped or fused into adjacent lexical tokens. Combining marks always stay inside the span of their base character.
8. **Line boundaries**: `BoundaryLink` instances connect tokens **strictly inside one `MisraIR`**. Accidental Izāfat/compound links across misra line breaks are forbidden by schema validation.

## 4. Boundary Taxonomy & Traceable Conjunctions

Every inter-token link uses the 5-class `BoundaryType` enum:
- `SPACE` — ordinary word separation (do **not** assume adjacent nouns take Izāfat).
- `COMPOUND` — compound hyphen without inserted Izāfat vowel (e.g., `خوں شدن` → `ḳhūñ-shudan` / `ख़ूँ-शुदन`).
- `IZAFAT` — Izāfat connector (`-e-` / `-ए-`), whether `EXPLICIT_MARK` or inferred (`LEXICON`/`RULE`/`CONTEXT_MODEL`). Explicit and inferred links may coexist in the same chain (as seen in `S09-C01-L1`).
- `ATF` — Waw-e-Atf connector (`-o-` / `-ओ-`). **Source traceability rule**: a written standalone `و` remains its own `SourceToken` (`is_written_conjunction=True`) with its own code-point span, and the `BoundaryLink` references it via `connector_token_id` even though rendered output emits `-o-` once (e.g., pattern seen in `G04-C02-L1`).
- `UNRESOLVED` — ambiguous boundary retained for review rather than fabricated certainty.

## 5. Vowel Equivalences & Reference Fidelity vs Accepted Pronunciation

- **Vowel equivalence policy**: Literal double vowels `aa`, `ii`, `uu` and macron vowels `ā`, `ī`, `ū` are documented as **possible equivalences requiring contextual review** — never blind global regex replacement (e.g., `G02-C05` mixes `Dūbne` and `Duub` within the same couplet).
- **Exact reference fidelity vs accepted pronunciation**:
  - Original supplied strings remain immutable for exact provenance auditing.
  - Suspicious or non-standard readings (e.g., `S07-C01-L1`: `mary`) are **never silently repaired**; they stay flagged `PENDING_HUMAN_REVIEW` / `UNRESOLVED` until a qualified human reviewer accepts a reading or adds an entry to `alternatives`.
- **Style anchor (public fixture `dev_sher_001`)**:
  - `کیا وجہ کہیں خوں شدن دل کی پیارے` → `क्या वजह कहें ख़ूँ-शुदन-ए-दिल की पियारे` / `kyā vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre`
  - `دیکھو تو ہو آئینے میں تم جنبش لب کو` → `देखो तो हो आईने में तुम जुम्बिश-ए-लब को` / `dekho to ho ā.īne meñ tum jumbish-e-lab ko`

## 6. M2 Audit Summary (Private Reference Pack — Aggregate Only)

Verified locally on `data/private/Harf_Reference/` (excluded from Git; zero private verses copied here):
- `114` unique line IDs, `57` couplets (all exactly two ordered lines `L1`, `L2`), `20` standalone shers (`S01`–`S20`), `5` ghazals (`G01: 9, G02: 9, G03: 6, G04: 9, G05: 4`), `4` unpaired screenshots matching `manifest.json`.
- Per-line literal connector counts match exactly across all 114 lines (`-e-`/`-ए-`: `61`/`61`, `0` mismatches; `-o-`/`-ओ-`: `12`/`12`, `0` mismatches). *Count agreement does not prove semantic correctness.*
- Aggregate clues: `51` lines contain literal `aa`/`ii`/`uu`; `108` contain macron `ā`/`ī`/`ū`; `4` contain explicit Urdu diacritics; `12` contain standalone `و`; `38` contain hamza forms.
- Qualitative development-only groups inspected: `S07`, `S09`, `G02-C05`, `G04-C02`. All remaining groups stay unassigned pending provenance & human review.

## 7. Unresolved Editorial Decisions (For Project Owner Review Before M4/M5)

*Working provisional defaults for M3 are documented in [harf_transliteration_standard.md](harf_transliteration_standard.md) (`1.0.0-provisional`). Confirm or amend:*

1. **Canonical Roman retroflexes**: Choose one canonical output (`ḍ`/`ṭ` vs `D`/`T`) while keeping supplied variants in `alternatives`.
2. **Canonical Roman long vowels**: Standardise exclusively on macrons (`ā`/`ī`/`ū`) vs tolerating `aa`/`ii`/`uu` in accepted alternatives.
3. **Word-internal dot/hiatus rules**: Formalise exact conditions emitting `.` (`vaj.h`, `ā.īne`, `ga.e`).
4. **Devanagari nasalisation**: Standardise *chandrabindu* (`ँ`) vs *anusvāra* (`ं`) for long vowels vs short vowels + labial assimilation (`जुम्बिश` vs `जुंबिश`).
5. **Silent `he` Izāfat & `S07-C01-L1` (`mary`)**: Confirm authoritative edition reading and whether silent-`he` Izāfat renders `-e-` vs `-ye-`.
6. **Arabic `ال` definite article**: Sun/moon letter assimilation policy (e.g., `-ud-` vs `-ul-`).
7. **Takhallus mark rendering**: Decide whether `U+0614` (`ؔ`) stays Urdu-only or maps to any Roman/Devanagari marker.

## M8 Addendum — Explicit Evidence & Persian Plural `ہائے`

- **Word-final explicit Izāfat** (`unicode_utils.py`): Recognises word-final `U+0650` (zer), precomposed `ۂ` (`U+06C2`), and decomposed `ۂ` (`U+06C1 U+0654`) / `هٔ` (`U+0647 U+0654`) only. Word-internal zer (`کِتاب`) is never treated as Izāfat.
- **Persian plural + Izāfat (`ہائے`)** (`persian_grammar.py`): Contextual multi-token rule encoding `Noun/Infinitive + ہائے + Modifier` as `COMPOUND` (`-`) + `हा`/`hā` + `IZAFAT` (`-ए-`/`-e-`), yielding **`-हा-ए-`** / **`-hā-e-`** without discarding or duplicating source tokens. Interjection uses (`ہائے رے قسمت`, `ہائے میں مر گیا`, line-initial/punctuation-separated `ہائے!`) remain untouched.
- **Vowel-final `ائے`/`وئے`/`ۓ` note**: Candidate evidence only (excludes native Urdu verbs/nouns such as `آئے`, `گئے`, `لائے`, `چائے`). Target deduplication of doubled `-e-` (`sadāe-e-` → `ṣadā-e-`) is identified as a top follow-up item (`docs/m8_izafat_error_analysis.md`).
