# Linguistic Specification (Draft — Formalise in M2)

## Authoritative Development Example

Stored verbatim in UTF-8 at [dev_sher.json](../data/fixtures/dev_sher.json) (development only; never held-out benchmark):

| Script | Text |
| --- | --- |
| Urdu | `کیا وجہ کہیں خوں شدن دل کی پیارے`<br>`دیکھو تو ہو آئینے میں تم جنبش لب کو` |
| Devanagari | `क्या वजह कहें ख़ूँ-शुदन-ए-दिल की पियारे`<br>`देखो तो हो आईने में तुम जुम्बिश-ए-लब को` |
| Roman Urdu | `kyā vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre`<br>`dekho to ho ā.īne meñ tum jumbish-e-lab ko` |

Initial Roman spelling follows these Rekhta-inspired conventions; Harf's formal spelling specification will be locked during M2 after reviewing authoritative references.

## Required Linguistic Phenomena (20 Items)

1. Explicit Izāfat
2. Implicit Izāfat restoration
3. Multiple and nested Izāfat constructions
4. Short vowel restoration
5. Zabar, Zer, and Pesh
6. Long vowel preservation
7. Nasalisation and Noon Ghunna
8. Nuqta preservation
9. Persian compound recognition
10. Arabic-origin vocabulary
11. Waw-e-Atf
12. Hamza
13. Tashdid
14. Aspirated consonants
15. Classical Urdu pronunciations
16. Context-dependent pronunciation
17. Poetic contractions and expansions
18. Word-internal pronunciation markers (e.g., `vaj.h`, `ā.īne`)
19. Preservation of misra and sher boundaries
20. Right-to-left (RTL) and left-to-right (LTR) text handling

## Boundary Taxonomy

Do **not** assume every adjacent noun pair requires Izāfat. Distinguish at least:

1. **Ordinary space**
2. **Compound hyphen** — e.g., `خوں شدن` → `خُوں-شُدَن` → `ख़ूँ-शुदन` / `ḳhūñ-shudan`
3. **Izāfat connector** — e.g., `جنبش لب` → `जुम्बिश-ए-लब` / `jumbish-e-lab`
4. **Waw-e-Atf construction**
5. **Unresolved / ambiguous boundary** (preserve alternatives rather than fabricating certainty)

Note: `خوں شدن دل` combines both a compound hyphen and an Izāfat connector (`ख़ूँ-शुदन-ए-दिल` / `ḳhūñ-shudan-e-dil`).
