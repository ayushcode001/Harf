import { useMemo, useState } from 'react'
import { CopyButton } from '@/components/CopyButton'
import {
  AnnotatedLine,
  type AnnotationDetail,
} from '@/features/transliteration/AnnotatedLine'
import type { ReadingLayout, ScriptFilter } from '@/hooks/useReadingPreferences'
import type { DiagnosticLine, TransliterateResponse } from '@/types/api'

interface ReadingViewProps {
  result: TransliterateResponse
  fontScale: number
  scriptFilter: ScriptFilter
  layout: ReadingLayout
  highlightsEnabled: boolean
  onScriptFilterChange: (next: ScriptFilter) => void
  onLayoutChange: (next: ReadingLayout) => void
  onToggleHighlights: () => void
  onIncreaseFont: () => void
  onDecreaseFont: () => void
  onResetFont: () => void
  onEditInput: () => void
  onStartAgain: () => void
}

function buildFallbackLines(result: TransliterateResponse): DiagnosticLine[] {
  const uLines = result.original.split('\n')
  const dLines = result.devanagari.split('\n')
  const rLines = result.roman.split('\n')
  return uLines.map((orig, idx) => ({
    line_id: `L${idx + 1}`,
    original: orig,
    devanagari: dLines[idx] ?? '',
    roman: rLines[idx] ?? '',
    segments: [],
  }))
}

export function ReadingView({
  result,
  fontScale,
  scriptFilter,
  layout,
  highlightsEnabled,
  onScriptFilterChange,
  onLayoutChange,
  onToggleHighlights,
  onIncreaseFont,
  onDecreaseFont,
  onResetFont,
  onEditInput,
  onStartAgain,
}: ReadingViewProps) {
  const [selectedNote, setSelectedNote] = useState<AnnotationDetail | null>(null)

  const lines = useMemo(
    () => (result.diagnostics?.lines?.length ? result.diagnostics.lines : buildFallbackLines(result)),
    [result],
  )

  const counts = useMemo(() => {
    let izafat = 0
    let compound = 0
    let atf = 0
    let uncertain = 0
    for (const line of lines) {
      for (const seg of line.segments) {
        if (seg.kind === 'boundary') {
          if (seg.boundary_type === 'IZAFAT') izafat += 1
          else if (seg.boundary_type === 'COMPOUND') compound += 1
          else if (seg.boundary_type === 'ATF') atf += 1
        } else if (
          seg.kind === 'token' &&
          (seg.uncertainty === 'UNRESOLVED' || seg.review_required)
        ) {
          uncertain += 1
        }
      }
    }
    return { izafat, compound, atf, uncertain }
  }, [lines])

  const showUrdu = scriptFilter === 'all' || scriptFilter === 'urdu'
  const showDeva = scriptFilter === 'all' || scriptFilter === 'deva'
  const showRoman = scriptFilter === 'all' || scriptFilter === 'roman'
  const execStatus = result.metadata.execution_status
  const isLive = Boolean(result.metadata.model_id)
  const prov = result.metadata.selection_provenance
  const statusLabel =
    execStatus === 'hybrid_failed'
      ? 'AI Hybrid · Partial result'
      : execStatus === 'hybrid_degraded'
        ? 'AI Hybrid · Partial result'
        : execStatus === 'hybrid_ok' || isLive
          ? 'AI Hybrid · Powered by Sarvam Token Factory'
          : 'Offline · Local processing'

  return (
    <section aria-label="Transliterated reading view" className="mt-6">
      {/* Compact secondary reading toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--harf-rule)] pb-4">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onEditInput}
            className="harf-btn harf-interactive rounded border border-[var(--harf-rule)] px-2.5 py-1 text-[0.78rem] text-[var(--harf-ink-secondary)] hover:border-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)] cursor-pointer"
          >
            Edit Input
          </button>
          <button
            type="button"
            onClick={onStartAgain}
            className="harf-btn harf-interactive rounded px-2 py-1 text-[0.78rem] text-[var(--harf-ink-secondary)] hover:bg-[var(--harf-surface)] hover:text-[var(--harf-ink)] cursor-pointer"
          >
            Start Again
          </button>
          <button
            type="button"
            aria-pressed={highlightsEnabled}
            onClick={onToggleHighlights}
            className={`harf-btn harf-interactive rounded border px-2.5 py-1 text-[0.78rem] cursor-pointer ${
              highlightsEnabled
                ? 'border-[var(--harf-accent)] bg-[var(--harf-accent-soft)] text-[var(--harf-accent)]'
                : 'border-[var(--harf-rule)] text-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)]'
            }`}
          >
            Highlights
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-label="Reading layout"
            className="inline-flex rounded border border-[var(--harf-rule)] bg-[var(--harf-surface)] p-0.5"
          >
            <button
              type="button"
              aria-pressed={layout === 'stacked'}
              onClick={() => onLayoutChange('stacked')}
              className={`harf-btn harf-interactive rounded-[3px] px-2 py-0.5 text-[0.76rem] cursor-pointer ${
                layout === 'stacked'
                  ? 'bg-[var(--harf-surface-elevated)] font-medium text-[var(--harf-ink)]'
                  : 'text-[var(--harf-ink-secondary)]'
              }`}
            >
              Stacked
            </button>
            <button
              type="button"
              aria-pressed={layout === 'interlinear'}
              onClick={() => onLayoutChange('interlinear')}
              className={`harf-btn harf-interactive rounded-[3px] px-2 py-0.5 text-[0.76rem] cursor-pointer ${
                layout === 'interlinear'
                  ? 'bg-[var(--harf-surface-elevated)] font-medium text-[var(--harf-ink)]'
                  : 'text-[var(--harf-ink-secondary)]'
              }`}
            >
              Line-by-Line
            </button>
          </div>

          <div className="flex items-center gap-1" role="group" aria-label="Text size">
            <button
              type="button"
              onClick={onDecreaseFont}
              aria-label="Decrease text size"
              className="harf-btn harf-interactive rounded px-1.5 py-1 text-[0.8rem] text-[var(--harf-ink-secondary)] hover:bg-[var(--harf-surface)] hover:text-[var(--harf-ink)] cursor-pointer"
            >
              A−
            </button>
            <button
              type="button"
              onClick={onResetFont}
              aria-label={`Reset text size (currently ${Math.round(fontScale * 100)}%)`}
              title="Reset text size to 100%"
              className="harf-btn harf-interactive font-mono-label rounded px-1 py-1 text-[0.74rem] text-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)] cursor-pointer"
            >
              {Math.round(fontScale * 100)}%
            </button>
            <button
              type="button"
              onClick={onIncreaseFont}
              aria-label="Increase text size"
              className="harf-btn harf-interactive rounded px-1.5 py-1 text-[0.8rem] text-[var(--harf-ink-secondary)] hover:bg-[var(--harf-surface)] hover:text-[var(--harf-ink)] cursor-pointer"
            >
              A+
            </button>
          </div>
        </div>
      </div>

      {/* Script visibility filter */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--harf-rule)] py-2.5">
        <div
          role="group"
          aria-label="Visible scripts"
          className="inline-flex flex-wrap gap-1.5"
        >
          {(
            [
              ['all', 'All'],
              ['urdu', 'Urdu'],
              ['deva', 'Devanagari'],
              ['roman', 'Roman'],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              aria-pressed={scriptFilter === key}
              onClick={() => onScriptFilterChange(key)}
              className={`harf-btn harf-interactive rounded-[3px] px-2.5 py-1 text-[0.76rem] cursor-pointer ${
                scriptFilter === key
                  ? 'bg-[var(--harf-surface)] font-medium text-[var(--harf-ink)]'
                  : 'text-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)]'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <span className="font-mono-label text-[0.72rem] text-[var(--harf-ink-secondary)]">
          {statusLabel}
          {result.status !== 'complete' &&
          execStatus !== 'hybrid_degraded' &&
          execStatus !== 'hybrid_failed'
            ? ' · Partial result'
            : ''}
        </span>
      </div>

      {/* Status notice for degraded/failed Hybrid, partial results, or cross-script warnings */}
      {execStatus === 'hybrid_failed' || execStatus === 'hybrid_degraded' ? (
        <div
          role="status"
          aria-live="polite"
          className="mt-4 rounded border-l-2 border-[var(--harf-warn)] bg-[var(--harf-warn-soft)] px-4 py-2.5 text-[0.84rem] text-[var(--harf-ink)]"
        >
          {execStatus === 'hybrid_failed'
            ? 'AI Hybrid could not complete this request. Showing trusted local lexicon readings instead — retry or switch to Offline mode.'
            : 'AI Hybrid partially degraded (some decisions used local lexical fallback or could not be validated). Review flagged items carefully.'}
        </div>
      ) : result.status !== 'complete' || result.unresolved.length > 0 ? (
        <div
          role="status"
          aria-live="polite"
          className="mt-4 rounded border-l-2 border-[var(--harf-warn)] bg-[var(--harf-warn-soft)] px-4 py-2.5 text-[0.84rem] text-[var(--harf-ink)]"
        >
          {result.unresolved.length > 0
            ? `${result.unresolved.length} word${result.unresolved.length === 1 ? '' : 's'} not found in the local lexicon and rendered via character fallback.`
            : 'Some validation warnings were raised. Review highlighted items before relying on them.'}
        </div>
      ) : null}

      {/* STACKED VIEW (Design A default) */}
      {layout === 'stacked' ? (
        <div>
          {showUrdu ? (
            <article className="border-b border-[var(--harf-rule)] py-7">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="m-0 text-[0.78rem] font-normal text-[var(--harf-ink-secondary)]">
                  Original Urdu
                </h2>
                <CopyButton text={result.original} label="Copy Urdu" />
              </div>
              <div className="harf-verse-urdu" dir="rtl" lang="ur">
                {lines.map((line, i) =>
                  line.original === '' ? (
                    <div key={`${line.line_id}-${i}`} className="h-5" aria-hidden="true" />
                  ) : (
                    <p key={`${line.line_id}-${i}`} className="m-0">
                      {line.original}
                    </p>
                  ),
                )}
              </div>
            </article>
          ) : null}

          {showDeva ? (
            <article className="border-b border-[var(--harf-rule)] py-7">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="m-0 text-[0.78rem] font-normal text-[var(--harf-ink-secondary)]">
                  Devanagari
                </h2>
                <CopyButton text={result.devanagari} label="Copy Devanagari" />
              </div>
              <div className="harf-verse-deva" dir="ltr" lang="hi">
                {lines.map((line, i) =>
                  line.original === '' ? (
                    <div key={`${line.line_id}-${i}`} className="h-5" aria-hidden="true" />
                  ) : (
                    <p key={`${line.line_id}-${i}`} className="m-0 mb-2 last:mb-0">
                      {line.segments.length > 0 ? (
                        <AnnotatedLine
                          segments={line.segments}
                          script="deva"
                          highlightsEnabled={highlightsEnabled}
                          onSelectAnnotation={setSelectedNote}
                        />
                      ) : (
                        line.devanagari
                      )}
                    </p>
                  ),
                )}
              </div>
            </article>
          ) : null}

          {showRoman ? (
            <article className="border-b border-[var(--harf-rule)] py-7">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="m-0 text-[0.78rem] font-normal text-[var(--harf-ink-secondary)]">
                  Roman Urdu
                </h2>
                <CopyButton text={result.roman} label="Copy Roman Urdu" />
              </div>
              <div className="harf-verse-roman" dir="ltr" lang="ur-Latn">
                {lines.map((line, i) =>
                  line.original === '' ? (
                    <div key={`${line.line_id}-${i}`} className="h-5" aria-hidden="true" />
                  ) : (
                    <p key={`${line.line_id}-${i}`} className="m-0 mb-2 last:mb-0">
                      {line.segments.length > 0 ? (
                        <AnnotatedLine
                          segments={line.segments}
                          script="roman"
                          highlightsEnabled={highlightsEnabled}
                          onSelectAnnotation={setSelectedNote}
                        />
                      ) : (
                        line.roman
                      )}
                    </p>
                  ),
                )}
              </div>
            </article>
          ) : null}
        </div>
      ) : (
        /* INTERLINEAR LINE-BY-LINE VIEW (Design C) */
        <div>
          {lines.map((line, i) =>
            line.original === '' ? (
              <div key={`${line.line_id}-${i}`} className="h-6 border-b border-[var(--harf-rule)]" aria-hidden="true" />
            ) : (
              <article
                key={`${line.line_id}-${i}`}
                className="grid grid-cols-1 gap-2 border-b border-[var(--harf-rule)] py-6 sm:grid-cols-[44px_1fr] sm:gap-4"
              >
                <div className="font-mono-label text-[0.74rem] text-[var(--harf-accent)] sm:pt-3">
                  {line.line_id}
                </div>
                <div className="min-w-0 space-y-2.5">
                  {showUrdu ? (
                    <p className="harf-verse-urdu m-0" dir="rtl" lang="ur">
                      {line.original}
                    </p>
                  ) : null}
                  {showDeva ? (
                    <p className="harf-verse-deva m-0" dir="ltr" lang="hi">
                      {line.segments.length > 0 ? (
                        <AnnotatedLine
                          segments={line.segments}
                          script="deva"
                          highlightsEnabled={highlightsEnabled}
                          onSelectAnnotation={setSelectedNote}
                        />
                      ) : (
                        line.devanagari
                      )}
                    </p>
                  ) : null}
                  {showRoman ? (
                    <p className="harf-verse-roman m-0" dir="ltr" lang="ur-Latn">
                      {line.segments.length > 0 ? (
                        <AnnotatedLine
                          segments={line.segments}
                          script="roman"
                          highlightsEnabled={highlightsEnabled}
                          onSelectAnnotation={setSelectedNote}
                        />
                      ) : (
                        line.roman
                      )}
                    </p>
                  ) : null}
                </div>
              </article>
            ),
          )}

          <div className="mt-4 flex flex-wrap gap-2">
            {showUrdu ? <CopyButton text={result.original} label="Copy Urdu" visibleLabel="Copy Urdu" /> : null}
            {showDeva ? <CopyButton text={result.devanagari} label="Copy Devanagari" visibleLabel="Copy Devanagari" /> : null}
            {showRoman ? <CopyButton text={result.roman} label="Copy Roman Urdu" visibleLabel="Copy Roman" /> : null}
          </div>
        </div>
      )}

      {/* Interactive annotation explanation panel (updates on hover, focus, or tap) */}
      {selectedNote ? (
        <div
          role="status"
          aria-live="polite"
          className="mt-4 flex flex-wrap items-start justify-between gap-3 rounded border-l-2 border-[var(--harf-accent)] bg-[var(--harf-surface)] px-4 py-3 text-[0.84rem] text-[var(--harf-ink)]"
        >
          <div className="min-w-0">
            <p className="m-0 font-medium">{selectedNote.title}</p>
            <p className="m-0 mt-1 text-[var(--harf-ink-secondary)] leading-relaxed">
              {selectedNote.urduPair ? (
                <>
                  Between{' '}
                  <span dir="rtl" lang="ur" className="font-nastaliq text-[1.08rem] leading-[1.8] text-[var(--harf-ink)]">
                    {selectedNote.urduPair[0]}
                  </span>{' '}
                  and{' '}
                  <span dir="rtl" lang="ur" className="font-nastaliq text-[1.08rem] leading-[1.8] text-[var(--harf-ink)]">
                    {selectedNote.urduPair[1]}
                  </span>
                  .{' '}
                </>
              ) : null}
              {selectedNote.description} Source:{' '}
              <span className="font-mono-label text-[0.76rem]">{selectedNote.source}</span>
            </p>
          </div>
          <button
            type="button"
            onClick={() => setSelectedNote(null)}
            className="harf-btn harf-interactive rounded px-2 py-0.5 text-[0.76rem] text-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)] cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      ) : null}

      {/* Honest legend & provenance footer */}
      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 text-[0.78rem] text-[var(--harf-ink-secondary)]">
        <div className="flex flex-wrap items-center gap-4">
          <span className="inline-flex items-center gap-1.5">
            <span className="harf-conn-izafat rounded-[2px] px-1 font-roman text-[0.88rem]">-e-</span>
            Izāfat ({counts.izafat})
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="harf-conn-compound rounded-[2px] px-1.5 font-roman text-[0.88rem]">-</span>
            Compound ({counts.compound})
          </span>
          {counts.atf > 0 ? (
            <span className="inline-flex items-center gap-1.5">
              <span className="harf-conn-atf rounded-[2px] px-1 font-roman text-[0.88rem]">-o-</span>
              Atf ({counts.atf})
            </span>
          ) : null}
          {counts.uncertain > 0 ? (
            <span className="inline-flex items-center gap-1.5">
              <span className="harf-tok-uncertain text-[0.8rem]">abc</span>
              Uncertain ({counts.uncertain})
            </span>
          ) : null}
        </div>
        <span className="font-mono-label text-[0.72rem]">
          {prov
            ? `${prov.trusted_l1} curated · ${prov.open_l2_tier_a + prov.open_l2_tier_b} dictionary · ${prov.unresolved} fallback · not human-verified`
            : result.metadata.annotations_available === false
              ? `line-level contextual reading${result.metadata.cache_hit ? ' · cached' : ''} · not human-verified`
              : `${result.metadata.latency_ms} ms · not human-verified`}
        </span>
      </div>
    </section>
  )
}
