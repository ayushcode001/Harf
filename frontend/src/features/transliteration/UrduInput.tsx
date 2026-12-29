import { useCallback, useId, useState, type KeyboardEvent } from 'react'
import type { HealthResponse, TransliterateMode } from '@/types/api'

/** Permission-cleared development fixture Urdu input only (no hardcoded outputs). */
export const EXAMPLE_URDU_COUPLET =
  'کیا وجہ کہیں خوں شدن دل کی پیارے\nدیکھو تو ہو آئینے میں تم جنبش لب کو'

interface UrduInputProps {
  value: string
  mode: TransliterateMode
  loading: boolean
  health: HealthResponse | null
  healthError: string | null
  onChange: (next: string) => void
  onModeChange: (next: TransliterateMode) => void
  onSubmit: (textOverride?: string, modeOverride?: TransliterateMode) => void
  onClear: () => void
  onSwitchToPage?: () => void
}

export function UrduInput({
  value,
  mode,
  loading,
  health,
  healthError,
  onChange,
  onModeChange,
  onSubmit,
  onClear,
  onSwitchToPage,
}: UrduInputProps) {
  const textareaId = useId()
  const helperId = useId()
  const [pasteError, setPasteError] = useState<string | null>(null)
  const [validationMsg, setValidationMsg] = useState<string | null>(null)

  const maxChars = health?.max_transliterate_chars ?? 2000
  const maxLines = health?.max_transliterate_lines ?? 20
  const liveEnabled = Boolean(health?.live_inference_enabled)

  const charCount = value.length
  const lineCount = value.length === 0 ? 0 : value.split('\n').length
  const overChars = charCount > maxChars
  const overLines = lineCount > maxLines

  const handlePaste = useCallback(async () => {
    setPasteError(null)
    try {
      if (!navigator.clipboard?.readText) {
        throw new Error('Clipboard read unavailable')
      }
      const clip = await navigator.clipboard.readText()
      if (clip) {
        onChange(clip)
        setValidationMsg(null)
      }
    } catch {
      setPasteError('Clipboard access blocked. Use Ctrl+V inside the text box.')
    }
  }, [onChange])

  const handleSubmit = useCallback(() => {
    if (!value.trim()) {
      setValidationMsg('Enter Urdu poetry or select “Try an example” first.')
      return
    }
    if (overChars) {
      setValidationMsg(`Input exceeds the ${maxChars.toLocaleString()} character limit.`)
      return
    }
    if (overLines) {
      setValidationMsg(`Input exceeds the ${maxLines} line limit. Split longer ghazals into smaller passages.`)
      return
    }
    setValidationMsg(null)
    onSubmit()
  }, [value, overChars, overLines, maxChars, maxLines, onSubmit])

  const handleKeyDown = useCallback(
    (e: KeyboardEvent<HTMLTextAreaElement>) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
        e.preventDefault()
        handleSubmit()
      }
    },
    [handleSubmit],
  )

  return (
    <section aria-labelledby={`${textareaId}-heading`} className="mt-7 sm:mt-9">
      <p className="m-0 mb-5 font-roman text-[1.32rem] sm:text-[1.45rem] leading-[1.35] text-[var(--harf-ink)]">
        Read Urdu poetry in the script you know.
      </p>

      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <label
          id={`${textareaId}-heading`}
          htmlFor={textareaId}
          className="text-[0.875rem] font-medium text-[var(--harf-ink-secondary)] cursor-pointer"
        >
          Enter Urdu poetry (Nastaliq)
        </label>
        <span
          className={`font-mono-label text-[0.76rem] ${
            overChars || overLines ? 'text-[var(--harf-error)]' : 'text-[var(--harf-ink-secondary)]'
          }`}
        >
          {charCount.toLocaleString()} / {maxChars.toLocaleString()} chars · {lineCount} / {maxLines} lines
        </span>
      </div>

      <div className="border-t border-b border-[var(--harf-rule)] focus-within:border-t-[var(--harf-accent)] py-3">
        <textarea
          id={textareaId}
          name="urdu_poetry"
          dir="rtl"
          lang="ur"
          autoComplete="off"
          spellCheck={false}
          aria-describedby={helperId}
          value={value}
          onChange={(e) => {
            onChange(e.target.value)
            if (validationMsg) setValidationMsg(null)
          }}
          onKeyDown={handleKeyDown}
          placeholder="یہاں اردو شعر یا غزل درج کریں…"
          rows={4}
          className="harf-interactive w-full min-h-[168px] resize-y border-0 bg-transparent px-1.5 py-2 font-nastaliq text-[1.6rem] sm:text-[1.72rem] leading-[2.45] text-right text-[var(--harf-ink)] placeholder:text-[var(--harf-ink-placeholder)]"
        />
      </div>

      {validationMsg ? (
        <p role="alert" className="mt-2.5 text-[0.84rem] text-[var(--harf-error)]">
          {validationMsg}
        </p>
      ) : null}
      {pasteError ? (
        <p role="status" aria-live="polite" className="mt-2 text-[0.82rem] text-[var(--harf-warn)]">
          {pasteError}
        </p>
      ) : null}

      <div className="mt-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-4">
          <button
            type="button"
            onClick={() => void handlePaste()}
            className="harf-btn harf-interactive border-0 border-b border-transparent bg-transparent px-0.5 py-1 text-[0.85rem] text-[var(--harf-ink-secondary)] hover:border-[var(--harf-rule)] hover:text-[var(--harf-ink)] cursor-pointer"
          >
            Paste
          </button>
          <button
            type="button"
            onClick={() => {
              onClear()
              setValidationMsg(null)
              setPasteError(null)
            }}
            className="harf-btn harf-interactive border-0 border-b border-transparent bg-transparent px-0.5 py-1 text-[0.85rem] text-[var(--harf-ink-secondary)] hover:border-[var(--harf-rule)] hover:text-[var(--harf-ink)] cursor-pointer"
          >
            Clear
          </button>
          <button
            type="button"
            onClick={() => {
              onChange(EXAMPLE_URDU_COUPLET)
              setValidationMsg(null)
              setPasteError(null)
            }}
            className="harf-btn harf-interactive border-0 border-b border-[var(--harf-accent)]/40 bg-transparent px-0.5 py-1 text-[0.85rem] font-medium text-[var(--harf-accent)] hover:border-[var(--harf-accent)] cursor-pointer"
          >
            Try an Example
          </button>
          {onSwitchToPage ? (
            <button
              type="button"
              onClick={onSwitchToPage}
              className="harf-btn harf-interactive border-0 border-b border-transparent bg-transparent px-0.5 py-1 text-[0.85rem] text-[var(--harf-ink-secondary)] hover:border-[var(--harf-rule)] hover:text-[var(--harf-ink)] cursor-pointer"
            >
              Upload a page
            </button>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div
            role="group"
            aria-label="Transliteration mode"
            className="inline-flex rounded border border-[var(--harf-rule)] bg-[var(--harf-surface)] p-0.5"
          >
            <button
              type="button"
              aria-pressed={mode === 'offline'}
              onClick={() => onModeChange('offline')}
              className={`harf-btn harf-interactive rounded-[3px] px-2.5 py-1 text-[0.78rem] cursor-pointer ${
                mode === 'offline'
                  ? 'bg-[var(--harf-surface-elevated)] font-medium text-[var(--harf-ink)]'
                  : 'text-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)]'
              }`}
            >
              Offline
            </button>
            <button
              type="button"
              aria-pressed={mode === 'hybrid'}
              disabled={!liveEnabled}
              title={
                liveEnabled
                  ? 'Uses Sarvam Token Factory for contextual pronunciation & Izāfat'
                  : 'Live AI inference is disabled on this server'
              }
              onClick={() => onModeChange('hybrid')}
              className={`harf-btn harf-interactive rounded-[3px] px-2.5 py-1 text-[0.78rem] ${
                !liveEnabled
                  ? 'cursor-not-allowed opacity-50 text-[var(--harf-ink-secondary)]'
                  : mode === 'hybrid'
                    ? 'bg-[var(--harf-surface-elevated)] font-medium text-[var(--harf-accent)] cursor-pointer'
                    : 'text-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)] cursor-pointer'
              }`}
            >
              AI Hybrid
            </button>
          </div>

          <button
            type="button"
            onClick={handleSubmit}
            disabled={loading || overChars || overLines}
            className="harf-btn harf-interactive rounded-[4px] bg-[var(--harf-accent)] px-5 py-2.5 text-[0.875rem] font-medium text-[var(--harf-accent-ink)] hover:bg-[var(--harf-accent-hover)] disabled:cursor-not-allowed disabled:opacity-60 cursor-pointer"
          >
            {loading ? 'Transliterating…' : 'Transliterate'}
          </button>
        </div>
      </div>

      <p
        id={helperId}
        className="mt-7 border-l-2 border-[var(--harf-accent)] bg-[var(--harf-surface)] px-4 py-3.5 font-roman text-[1.06rem] leading-[1.6] text-[var(--harf-ink-secondary)]"
      >
        {mode === 'hybrid' && liveEnabled ? (
          <>AI Hybrid sends the submitted Urdu text to Sarvam AI for contextual transliteration.</>
        ) : (
          <>
            Offline mode uses the local Urdu lexicon for Devanagari and Roman Urdu transliteration
            without sending your text externally.
            {liveEnabled
              ? ' Switch to AI Hybrid for context-aware pronunciation and poetic connections.'
              : ''}
          </>
        )}
      </p>

      {healthError ? (
        <p role="status" aria-live="polite" className="mt-3 text-[0.82rem] text-[var(--harf-warn)]">
          {healthError}
        </p>
      ) : null}
    </section>
  )
}
