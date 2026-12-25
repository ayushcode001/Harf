---
name: harf-literary-design
description: Design, implement, inspect and review Harf's multilingual literary reading interface, including Urdu Nastaliq, Devanagari, Roman Urdu, linguistic annotations, bidirectional text, responsive layouts and accessible reading experiences.
---

# Harf Literary Design Skill

Use this skill whenever designing, prototyping, building, or reviewing Harf's frontend UI, typography, reading layouts, linguistic annotations, themes, or responsive behavior.

## 1. Product Identity

Harf (`حرف` / `हर्फ़` — *One language. Three scripts.*) is a contemporary literary technology product that makes classical Urdu poetry accessible across scripts.

Its interface should feel thoughtfully crafted by a designer familiar with literature, typography, and digital reading applications — calm, intellectually curious, culturally authentic, precise, and restrained.

### Explicitly Avoid
- Generic AI chatbot or SaaS landing-page aesthetics
- Excessive cards, shadows, or oversized rounded corners
- Oversized promotional hero sections
- Blue/purple gradients, glassmorphism, or neon decoration
- Artificial parchment textures, ornamental borders, flowers, feathers, or old-manuscript pastiche
- Fake testimonials, fake statistics, or marketing fluff
- Unnecessary animations or decorative icons without functional purpose
- Excessive empty space that pushes actual poetry below the fold

## 2. Multilingual Typography

Preferred typefaces:
- **Urdu (Nastaliq)**: `Noto Nastaliq Urdu`
- **Devanagari**: `Noto Serif Devanagari`
- **Roman Urdu**: `EB Garamond`
- **Interface labels & controls**: `Inter` (or comparable neutral sans; tasteful monospace labels allowed only in technical-literary themes)

### Script-Specific Optical Scales & Rules
Equal CSS `font-size` values do **not** yield equal optical sizes across scripts. Maintain independent optical scaling variables per script (e.g., Urdu Nastaliq rendered slightly larger with generous line-height relative to Devanagari and Roman Urdu).

**Urdu (`lang="ur" dir="rtl"`)**:
- True right-to-left reading direction and line preservation
- Proper Nastaliq shaping; **never** apply positive `letter-spacing`
- Generous vertical line-height (`>= 2.15`) and padding so ascenders/descenders and combining marks/diacritics never clip
- Preserve Unicode combining marks and original punctuation (e.g., `،`, `؛`, `؟`, `ؔ`)

**Devanagari (`lang="hi" dir="ltr"`)**:
- Proper conjunct shaping, intact vowel matras, nuqtas (`क़`, `ख़`, `ग़`, `ज़`, `फ़`), chandrabindu, and anusvara
- Never split grapheme clusters across spans in a way that breaks shaping
- Clear `-ए-` (Izāfat) and `-ओ-` (Atf) connector display

**Roman Urdu (`lang="ur-Latn" dir="ltr"`)**:
- Preserve macrons (`ā`, `ī`, `ū`), nasal markers (`ñ`), under/over-dot consonants (`ṭ`, `ḍ`, `ṛ`, `ḳh`, `ġh`), internal dots (`vaj.h`, `ā.īne`), apostrophes (`'ġhālib'`), and meaningful capitalisation
- Preserve hyphenation differences between compounds (`-`), Izāfat (`-e-`), and Atf (`-o-`)

**Invariant**: Never alter linguistic output to accommodate visual layout.

## 3. Reading Experience

Support comfortable reading of:
- Individual words and short expressions
- Complete couplets (shers)
- Multiple couplets and longer passages (within backend limits)

Rules:
- Preserve exact misra/sher line breaks and blank-line stanza separators
- Keep reading controls visually secondary to the poem
- Provide clear font-size adjustments (with reset), independent script copy, script visibility toggles, and distraction-free reading comfort
- Do not build unsupported book/EPUB/PDF library workflows during M7

## 4. Linguistic Annotations

Use subtle, non-intrusive visual indicators backed **only** by validated backend metadata (never fabricated evidence or regex-guessed provenance):
- **Izāfat** (`-e-` / `-ए-`)
- **Atf** (`-o-` / `-ओ-`)
- **Compound hyphen** (`-`)
- **Ambiguous pronunciations** / **Unresolved readings**

Requirements:
- Highlight **only the connector** when annotating Izāfat/Atf (e.g., `-e-` inside `jumbish-e-lab`, `-ए-` inside `जुम्बिश-ए-लब`), never distort surrounding shaping
- Never rely on color alone (pair subtle color with underline/style/icon/label or ARIA explanation)
- Support hover, keyboard focus, and touch interactions
- Respect Harf's M2 Unicode code-point span contract (convert code-point offsets to UTF-16 code units accurately in JavaScript when slicing non-BMP text)

## 5. Visual Quality Assurance Checklist

Before declaring any UI task complete:
1. Run the real application in a browser (never rely solely on `tsc`/build).
2. Inspect rendered desktop (`1440×1000`) and mobile (`390×844` / `360px`) views.
3. Verify light and dark themes and WCAG 2.2 AA contrast.
4. Confirm fonts loaded (`document.fonts`).
5. Check Urdu Nastaliq glyph/diacritic clipping, Devanagari conjuncts/nuqtas, Roman diacritics, mixed RTL/LTR boundaries, long compounds, and multi-couplet passages.
6. Verify keyboard navigation, visible focus states, reduced motion, no overflow, and clean browser console.
7. Capture screenshots, inspect them critically, fix observable defects, and recapture after fixes.

## 6. Skill Coordination

- **`frontend-design`**: Creative direction, composition, distinctive non-generic visual identity.
- **`harf-literary-design`** *(this skill)*: Domain-specific Urdu/Devanagari/Roman typography, linguistic annotations, reading UX, and QA.
- **`web-design-guidelines`**: Accessibility, usability, responsive behavior, and final UI audit.
- **React best practices**: Only React 19 / TypeScript / Vite-applicable guidance (ignore Next.js/SSR rules).
- Coordinate with `urdu-linguistics` and `transliteration-engine` when touching linguistic rendering or alignment contracts.
