import type { BoundarySegment, RenderedSegment, TokenSegment } from '@/types/api'

export interface AnnotationDetail {
  id: string
  kind: 'boundary' | 'token'
  title: string
  description: string
  urduPair?: [string, string]
  source: string
}

interface AnnotatedLineProps {
  segments: RenderedSegment[]
  script: 'deva' | 'roman'
  highlightsEnabled: boolean
  onSelectAnnotation: (detail: AnnotationDetail) => void
}

function formatSourceLabel(raw: string): string {
  switch (raw) {
    case 'TOKEN_FACTORY':
      return 'AI Hybrid context'
    case 'LEXICON':
      return 'Local lexicon'
    case 'RULE':
      return 'Deterministic rule'
    case 'EXPLICIT_MARK':
      return 'Explicit Urdu mark'
    case 'FALLBACK':
      return 'Character fallback'
    default:
      return raw.replaceAll('_', ' ').toLowerCase()
  }
}

function formatEvidenceLabel(ev: string[]): string {
  if (ev.length === 0) return 'Inferred from poetic context'
  const mapped = ev.map((item) => {
    switch (item) {
      case 'EXPLICIT_MARK':
        return 'written directly in Urdu'
      case 'CONTEXT_MODEL':
        return 'recovered from context'
      case 'LEXICON':
        return 'recorded in the lexicon'
      case 'MWE':
        return 'known multi-word expression'
      default:
        return item.replaceAll('_', ' ').toLowerCase()
    }
  })
  return mapped.join(', ')
}

function formatBoundaryDetail(seg: BoundarySegment, script: 'deva' | 'roman'): AnnotationDetail {
  const connector = script === 'deva' ? seg.text_deva : seg.text_roman
  const urduPair: [string, string] | undefined =
    seg.from_surface && seg.to_surface ? [seg.from_surface, seg.to_surface] : undefined
  const evText = formatEvidenceLabel(seg.evidence)
  if (seg.boundary_type === 'IZAFAT') {
    const isExplicit = seg.evidence.includes('EXPLICIT_MARK')
    return {
      id: seg.boundary_id,
      kind: 'boundary',
      title: `${isExplicit ? 'Explicit' : 'Recovered'} Izāfat (${connector})`,
      description: `Persian genitive/modifier connector (${evText}).`,
      urduPair,
      source: formatSourceLabel(seg.decision_source),
    }
  }
  if (seg.boundary_type === 'ATF') {
    return {
      id: seg.boundary_id,
      kind: 'boundary',
      title: `Waw-e-Atf (${connector})`,
      description: `Coordinating conjunction rendered from written و (${evText}).`,
      urduPair,
      source: formatSourceLabel(seg.decision_source),
    }
  }
  return {
    id: seg.boundary_id,
    kind: 'boundary',
    title: `Compound Boundary (${connector})`,
    description: `Hyphenated compound without an Izāfat vowel (${evText}).`,
    urduPair,
    source: formatSourceLabel(seg.decision_source),
  }
}

function formatTokenDetail(seg: TokenSegment): AnnotationDetail {
  const tierLabel =
    seg.level === 'L1'
      ? 'Curated poetic lexicon'
      : seg.level === 'L2'
        ? 'Open Urdu dictionary'
        : 'No lexicon match'
  const metaParts = [seg.pos, seg.etymology].filter(Boolean).join(' · ')
  const statusText =
    seg.uncertainty === 'UNRESOLVED'
      ? 'Unresolved — fell back to deterministic character mapping.'
      : `Ambiguous (${seg.candidate_count} candidate readings) — verify reading in context.`
  return {
    id: seg.token_id,
    kind: 'token',
    title: `${seg.raw_surface} (${seg.uncertainty === 'UNRESOLVED' ? 'Unresolved' : 'Uncertain'})`,
    description: `${statusText} Entry: ${tierLabel}${metaParts ? ` · ${metaParts}` : ''}.`,
    source: formatSourceLabel(seg.decision_source),
  }
}

/**
 * Renders one misra strictly from validated backend `DiagnosticLine.segments[]`.
 * Never uses regular expressions to guess linguistic boundaries.
 */
export function AnnotatedLine({
  segments,
  script,
  highlightsEnabled,
  onSelectAnnotation,
}: AnnotatedLineProps) {
  return (
    <>
      {segments.map((seg, idx) => {
        const text = script === 'deva' ? seg.text_deva : seg.text_roman

        if (seg.kind === 'boundary') {
          if (
            highlightsEnabled &&
            (seg.boundary_type === 'IZAFAT' ||
              seg.boundary_type === 'COMPOUND' ||
              seg.boundary_type === 'ATF')
          ) {
            const detail = formatBoundaryDetail(seg, script)
            const cls =
              seg.boundary_type === 'IZAFAT'
                ? 'harf-conn-izafat'
                : seg.boundary_type === 'ATF'
                  ? 'harf-conn-atf'
                  : 'harf-conn-compound'
            return (
              <button
                key={`${seg.boundary_id}-${idx}`}
                type="button"
                aria-label={detail.title}
                onMouseEnter={() => onSelectAnnotation(detail)}
                onFocus={() => onSelectAnnotation(detail)}
                onClick={() => onSelectAnnotation(detail)}
                className={`harf-conn-btn harf-interactive ${cls}`}
              >
                {text}
              </button>
            )
          }
          return <span key={`${seg.boundary_id}-${idx}`}>{text}</span>
        }

        if (seg.kind === 'token') {
          // Highlight only genuinely unresolved or review-flagged tokens to keep poetry calm and readable.
          const isUncertain =
            highlightsEnabled && (seg.uncertainty === 'UNRESOLVED' || seg.review_required)
          if (isUncertain) {
            const detail = formatTokenDetail(seg)
            return (
              <button
                key={`${seg.token_id}-${idx}`}
                type="button"
                aria-label={detail.title}
                onMouseEnter={() => onSelectAnnotation(detail)}
                onFocus={() => onSelectAnnotation(detail)}
                onClick={() => onSelectAnnotation(detail)}
                className="harf-tok-uncertain harf-interactive"
              >
                {text}
              </button>
            )
          }
          return <span key={`${seg.token_id}-${idx}`}>{text}</span>
        }

        return <span key={`${seg.token_id}-${idx}`}>{text}</span>
      })}
    </>
  )
}
