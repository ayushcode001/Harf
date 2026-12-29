import { Loader2 } from 'lucide-react'
import type { StreamSherUnit } from '@/types/api'

interface LoadingStateProps {
  modeLabel: string
  progressMessage?: string | null
  partialUnits?: StreamSherUnit[]
  onCancel: () => void
}

export function LoadingState({
  modeLabel,
  progressMessage,
  partialUnits = [],
  onCancel,
}: LoadingStateProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="mt-6 border-y border-[var(--harf-rule)] py-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3 text-[0.95rem] text-[var(--harf-ink)]">
          <Loader2
            className="h-4 w-4 animate-spin text-[var(--harf-accent)] motion-reduce:animate-none"
            aria-hidden="true"
          />
          <span>{progressMessage ?? `Transliterating (${modeLabel})…`}</span>
        </div>
        <button
          type="button"
          onClick={onCancel}
          className="harf-btn harf-interactive rounded border border-[var(--harf-rule)] px-3 py-1.5 text-[0.82rem] text-[var(--harf-ink-secondary)] hover:border-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)] cursor-pointer"
        >
          Cancel
        </button>
      </div>

      {partialUnits.length > 0 ? (
        <div className="mt-5 space-y-4 border-t border-[var(--harf-rule)] pt-4">
          {partialUnits.map((unit) => (
            <div key={unit.unit_index} className="space-y-1.5">
              <p className="harf-verse-urdu m-0 text-[1.25rem]" dir="rtl" lang="ur">
                {unit.urdu_lines.join('\n')}
              </p>
              {unit.deva_lines.length > 0 ? (
                <p className="harf-verse-deva m-0 whitespace-pre-line" dir="ltr" lang="hi">
                  {unit.deva_lines.join('\n')}
                </p>
              ) : null}
              {unit.roman_lines.length > 0 ? (
                <p className="harf-verse-roman m-0 whitespace-pre-line" dir="ltr" lang="ur-Latn">
                  {unit.roman_lines.join('\n')}
                </p>
              ) : null}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  )
}
