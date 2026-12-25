import { Loader2 } from 'lucide-react'

interface LoadingStateProps {
  modeLabel: string
  onCancel: () => void
}

export function LoadingState({ modeLabel, onCancel }: LoadingStateProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="mt-6 flex flex-wrap items-center justify-between gap-4 border-y border-[var(--harf-rule)] py-5"
    >
      <div className="flex items-center gap-3 text-[0.95rem] text-[var(--harf-ink)]">
        <Loader2
          className="h-4 w-4 animate-spin text-[var(--harf-accent)] motion-reduce:animate-none"
          aria-hidden="true"
        />
        <span>Transliterating ({modeLabel})…</span>
      </div>
      <button
        type="button"
        onClick={onCancel}
        className="harf-btn harf-interactive rounded border border-[var(--harf-rule)] px-3 py-1.5 text-[0.82rem] text-[var(--harf-ink-secondary)] hover:border-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)] cursor-pointer"
      >
        Cancel
      </button>
    </div>
  )
}
