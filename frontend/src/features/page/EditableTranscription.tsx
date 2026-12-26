import { RotateCcw, Sparkles, WifiOff } from 'lucide-react'
import type { HealthResponse, OcrDocument } from '@/types/api'

interface EditableTranscriptionProps {
  previewUrl: string | null
  ocrDoc: OcrDocument
  editedText: string
  translitMode: 'offline' | 'hybrid'
  transliterating: boolean
  health: HealthResponse | null
  onTextChange: (next: string) => void
  onResetRaw: () => void
  onResetReconstructed: () => void
  onTranslitModeChange: (mode: 'offline' | 'hybrid') => void
  onTransliterate: () => void
  onStartOver: () => void
}

export function EditableTranscription({
  previewUrl,
  ocrDoc,
  editedText,
  translitMode,
  transliterating,
  health,
  onTextChange,
  onResetRaw,
  onResetReconstructed,
  onTranslitModeChange,
  onTransliterate,
  onStartOver,
}: EditableTranscriptionProps) {
  const page = ocrDoc.pages[0]
  const lineCount = editedText.split('\n').filter((ln) => ln.trim()).length
  const liveReady = Boolean(health?.live_inference_enabled)

  return (
    <section aria-labelledby="harf-edit-ocr-title" className="pt-8">
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <h2
            id="harf-edit-ocr-title"
            className="font-roman text-[1.4rem] font-normal text-[var(--harf-ink)] m-0"
          >
            Inspect &amp; edit transcription
          </h2>
          <p className="mt-1 m-0 font-mono-label text-[0.75rem] text-[var(--harf-ink-secondary)]">
            {ocrDoc.provider === 'sarvam_doc_ai' ? 'Sarvam Document AI' : 'Tesseract Local Urdu'} ·{' '}
            {ocrDoc.preprocessing?.variant ?? 'P0'} · {(ocrDoc.processing_time_ms / 1000).toFixed(2)}s ·{' '}
            {lineCount} line{lineCount === 1 ? '' : 's'}
            {page?.confidence != null ? ` · conf ${(page.confidence * 100).toFixed(0)}%` : ''}
            {ocrDoc.estimated_cost_inr != null ? ` · est. ₹${ocrDoc.estimated_cost_inr.toFixed(2)}` : ''}
          </p>
        </div>

        <button
          type="button"
          onClick={onStartOver}
          className="harf-btn harf-interactive rounded border border-[var(--harf-rule)] bg-transparent px-3 py-1.5 text-[0.8125rem] text-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)] cursor-pointer"
        >
          Upload another page
        </button>
      </div>

      {ocrDoc.warnings.length > 0 ? (
        <ul className="mb-4 m-0 list-none space-y-1.5 rounded border border-[var(--harf-rule)] bg-[var(--harf-surface)] p-3 text-[0.8125rem] text-[var(--harf-ink-secondary)]">
          {ocrDoc.warnings.map((w, idx) => (
            <li key={`${w.code}-${idx}`}>
              <span className="font-mono-label text-[0.72rem] uppercase tracking-wider text-[var(--harf-warn)] mr-2">
                {w.severity}
              </span>
              {w.message}
            </li>
          ))}
        </ul>
      ) : null}

      <div className="grid grid-cols-1 gap-5 md:grid-cols-[minmax(220px,34%)_1fr] items-start">
        {previewUrl ? (
          <div className="overflow-hidden rounded border border-[var(--harf-rule)] bg-[var(--harf-surface)] p-2">
            <img
              src={previewUrl}
              alt={`Source page ${ocrDoc.filename}`}
              className="block w-full max-h-[560px] object-contain"
            />
            <p className="m-0 mt-2 truncate text-center font-mono-label text-[0.7rem] text-[var(--harf-ink-secondary)]">
              {ocrDoc.filename}
            </p>
          </div>
        ) : null}

        <div className="flex flex-col gap-3 min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label htmlFor="harf-ocr-editor" className="text-[0.8125rem] font-medium text-[var(--harf-ink)]">
              Editable Urdu (Nastaliq)
            </label>
            <div className="flex flex-wrap items-center gap-2">
              {ocrDoc.reconstructed_text !== ocrDoc.raw_text ? (
                <button
                  type="button"
                  onClick={onResetReconstructed}
                  className="harf-btn harf-interactive inline-flex items-center gap-1 rounded border border-[var(--harf-rule)] bg-transparent px-2.5 py-1 text-[0.75rem] text-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)] cursor-pointer"
                >
                  <RotateCcw className="h-3 w-3" aria-hidden="true" />
                  <span>Reconstructed layout</span>
                </button>
              ) : null}
              <button
                type="button"
                onClick={onResetRaw}
                className="harf-btn harf-interactive inline-flex items-center gap-1 rounded border border-[var(--harf-rule)] bg-transparent px-2.5 py-1 text-[0.75rem] text-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)] cursor-pointer"
              >
                <RotateCcw className="h-3 w-3" aria-hidden="true" />
                <span>Reset to Raw OCR</span>
              </button>
            </div>
          </div>

          <textarea
            id="harf-ocr-editor"
            dir="rtl"
            lang="ur"
            rows={Math.max(4, Math.min(12, lineCount + 2))}
            value={editedText}
            onChange={(e) => onTextChange(e.target.value)}
            placeholder="Recognised Urdu lines will appear here…"
            className="harf-interactive w-full resize-y rounded border border-[var(--harf-rule)] bg-[var(--harf-surface-elevated)] px-4 py-3 font-nastaliq text-[1.45rem] leading-[2.35] text-[var(--harf-ink)]"
          />

          <p className="m-0 text-[0.78rem] text-[var(--harf-ink-secondary)]">
            Separate couplets with a blank line so Harf preserves sher boundaries during chunked transliteration.
          </p>

          <div className="mt-1 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--harf-rule)] pt-4">
            <div className="inline-flex rounded border border-[var(--harf-rule)] p-0.5" role="group" aria-label="Transliteration mode">
              <button
                type="button"
                disabled={!liveReady}
                aria-pressed={translitMode === 'hybrid'}
                onClick={() => onTranslitModeChange('hybrid')}
                className={`harf-btn harf-interactive inline-flex items-center gap-1.5 rounded-sm px-3 py-1.5 text-[0.8125rem] cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed ${
                  translitMode === 'hybrid'
                    ? 'bg-[var(--harf-accent)] text-[var(--harf-accent-ink)]'
                    : 'bg-transparent text-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)]'
                }`}
              >
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                <span>AI Hybrid</span>
              </button>
              <button
                type="button"
                aria-pressed={translitMode === 'offline'}
                onClick={() => onTranslitModeChange('offline')}
                className={`harf-btn harf-interactive inline-flex items-center gap-1.5 rounded-sm px-3 py-1.5 text-[0.8125rem] cursor-pointer ${
                  translitMode === 'offline'
                    ? 'bg-[var(--harf-accent)] text-[var(--harf-accent-ink)]'
                    : 'bg-transparent text-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)]'
                }`}
              >
                <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Offline</span>
              </button>
            </div>

            <button
              type="button"
              disabled={transliterating || !editedText.trim()}
              onClick={onTransliterate}
              className="harf-btn harf-interactive inline-flex items-center justify-center rounded bg-[var(--harf-accent)] px-5 py-2.5 text-[0.875rem] font-medium text-[var(--harf-accent-ink)] hover:bg-[var(--harf-accent-hover)] disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              {transliterating ? 'Transliterating page…' : 'Transliterate Page'}
            </button>
          </div>
        </div>
      </div>
    </section>
  )
}
