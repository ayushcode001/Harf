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

function formatBoundaryDetail(seg: BoundarySegment, script: 'deva' | 'roman'): AnnotationDetail {
  const connector = script === 'deva' ? seg.text_deva : seg.text_roman
  const urduPair: [string, string] | undefined =
    seg.from_surface && seg.to_surface ? [seg.from_surface, seg.to_surface] : undefined
  const ev = seg.evidence.length > 0 ? seg.evidence.join(', ') : 'NONE'
  if (seg.boundary_type === 'IZAFAT') {
    const isExplicit = seg.evidence.includes('EXPLICIT_MARK')
    return {
      id: seg.boundary_id,
      kind: 'boundary',
      title: `${isExplicit ? 'Explicit' : 'Recovered'} Izāfat (${connector})`,
      description: `Persian genitive/modifier connector. Evidence: ${ev}.`,
      urduPair,
      source: seg.decision_source,
    }
  }
  if (seg.boundary_type === 'ATF') {
    return {
      id: seg.boundary_id,
      kind: 'boundary',
      title: `Waw-e-Atf (${connector})`,
      description: `Coordinating conjunction rendered from written و. Evidence: ${ev}.`,
      urduPair,
      source: seg.decision_source,
    }
  }
  return {
    id: seg.boundary_id,
    kind: 'boundary',
    title: `Compound Boundary (${connector})`,
    description: `Hyphenated compound without an Izāfat vowel. Evidence: ${ev}.`,
    urduPair,
    source: seg.decision_source,
  }
}

function formatTokenDetail(seg: TokenSegment): AnnotationDetail {
  const tierLabel = seg.level && seg.tier ? `${seg.level} Tier ${seg.tier}` : seg.level ?? 'No lexicon match'
  const metaParts = [seg.pos, seg.etymology].filter(Boolean).join(' · ')
  const statusText =
    seg.uncertainty === 'UNRESOLVED'
      ? 'Unresolved — fell back to deterministic character mapping.'
      : `Ambiguous (${seg.candidate_count} candidate readings) — verify reading in context.`
  return {
    id: seg.token_id,
    kind: 'token',
    title: `${seg.raw_surface} (${seg.uncertainty === 'UNRESOLVED' ? 'Unresolved' : 'Uncertain'})`,
    description: `${statusText} Source: ${tierLabel}${metaParts ? ` · ${metaParts}` : ''}.`,
    source: seg.decision_source,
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
