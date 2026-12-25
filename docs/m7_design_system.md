# M7 Design System — Harf Literary Reading Interface

## 1. Visual Direction (Selected Recommended Blend)
- **Light mode (default)**: **Design A — Contemporary Literary** (warm ivory `#F7F3EC`, soft linen `#EFEAE0`, charcoal `#1E1B18`, restrained burgundy `#6B2434`, warm compound brown `#8A5624`, hairline `#DAD0C1`).
- **Dark mode**: **Design C — Technical Literary** (calm graphite `#14171A`, surface `#1B1F24`, warm off-white `#EDEAE2`, sage-emerald `#52C49A`, warm amber `#E3AF61`, hairline `#2A3037`).
- **Controls**: Design B's clean script visibility filter (`All` / `Urdu` / `Devanagari` / `Roman`) + **Stacked** / **Line-by-Line (Interlinear)** layout toggle.

## 2. Typography & Independent Optical Scales
| Script / Role | Font Family | Desktop Scale | Mobile Scale (`≤640px`) | Key Rules |
| --- | --- | --- | --- | --- |
| Urdu (Nastaliq) | `Noto Nastaliq Urdu` | `1.75rem`, `lh 2.45` | `1.34rem`, `lh 2.42` | `dir="rtl" lang="ur"`, `letter-spacing: 0`, `padding-inline: 0.45rem` |
| Devanagari | `Noto Serif Devanagari` | `1.38rem`, `lh 1.95` | `1.16rem`, `lh 1.92` | `dir="ltr" lang="hi"`, intact conjuncts/nuqtas |
| Roman Urdu | `EB Garamond` | `1.48rem`, `lh 1.65` | `1.22rem`, `lh 1.65` | `dir="ltr" lang="ur-Latn"`, intact diacritics & connectors |
| UI / Controls | `Inter` | `0.76rem–0.875rem` | Same | Sentence case, `focus-visible` outlines |
| Indices / Meta | `JetBrains Mono` | `0.72rem–0.76rem` | Same | `tabular-nums`, line IDs (`L1`/`L2`) & provenance only |

## 3. Component Structure (`frontend/src/`)
- `components/`: `AppHeader.tsx`, `CopyButton.tsx`, `LoadingState.tsx`, `ErrorState.tsx`
- `features/transliteration/`: `UrduInput.tsx`, `ReadingView.tsx`, `AnnotatedLine.tsx`
- `hooks/`: `useReadingPreferences.ts` (persists theme/scale/layout/filter/highlights only — **never** poetry), `useTransliteration.ts` (duplicate-submit guard, timeout, `AbortController`, stale-request protection)
- `services/api.ts` & `types/api.ts`: typed native `fetch` against `GET /api/health` and `POST /api/transliterate`

## 4. Linguistic Annotations (Backend-Driven, Zero Regex)
`POST /api/transliterate` accepts `include_diagnostics: true` and returns `diagnostics.lines[].segments[]` built directly from validated `SherIR` tokens and `BoundaryLink`s:
- **Izāfat** (`-e-` / `-ए-`): accent tint + inset underline
- **Compound** (`-`): warm amber tint + inset underline
- **Atf** (`-o-` / `-ओ-`): muted teal/sky tint + inset underline
- **Unresolved / review-flagged tokens**: wavy underline (model-resolved multi-candidate words stay clean to avoid reading clutter)
- Explanations render in an accessible `aria-live="polite"` panel with proper RTL `dir="rtl" lang="ur"` spans for Nastaliq token pairs.

## 5. Third-Party Skills Installed Locally (`.agents/skills/`)
- `frontend-design` (`anthropics/skills`, safe audit)
- `web-design-guidelines` (`vercel-labs/agent-skills`, safe audit)
- `vercel-react-best-practices` (`vercel-labs/agent-skills`, React 19/Vite rules only)
- `harf-literary-design` (project-authored custom skill)

## 6. Known Limitations
- Multi-couplet input is supported up to backend limits (`2,000` chars / `20` lines, shown dynamically from `/api/health`); chunked book/ghazal batching is outside M7.
- Live AI mode requires `ALLOW_LIVE_INFERENCE=true` + server-side `SARVAM_API_KEY`; otherwise the UI keeps `AI Hybrid` disabled and offers explicit Offline fallback on 503.
- Outputs are honestly labeled *not human-verified* (0 human-approved private gold couplets in HarfBench yet).
- Separate `360px` / `768px` / `1280px` screenshot captures were not run beyond `1440×1000` and `390×844` (CSS breakpoints cover narrow/tablet/desktop).
