import { AlertCircle } from 'lucide-react'

interface ErrorStateProps {
  message: string
  canRetryOffline: boolean
  onRetry: () => void
  onRetryOffline: () => void
}

export function ErrorState({
  message,
  canRetryOffline,
  onRetry,
  onRetryOffline,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      aria-live="polite"
      className="mt-6 rounded border-l-2 border-[var(--harf-error)] bg-[var(--harf-error-soft)] px-4 py-3.5 text-[0.9rem] text-[var(--harf-ink)]"
    >
      <div className="flex items-start gap-2.5">
        <AlertCircle
          className="mt-0.5 h-4 w-4 shrink-0 text-[var(--harf-error)]"
          aria-hidden="true"
        />
        <div className="min-w-0 flex-1">
          <p className="m-0 leading-relaxed">{message}</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={onRetry}
              className="harf-btn harf-interactive rounded border border-[var(--harf-rule)] bg-[var(--harf-surface-elevated)] px-3 py-1.5 text-[0.82rem] text-[var(--harf-ink)] hover:border-[var(--harf-ink-secondary)] cursor-pointer"
            >
              Retry
            </button>
            {canRetryOffline ? (
              <button
                type="button"
                onClick={onRetryOffline}
                className="harf-btn harf-interactive rounded bg-[var(--harf-accent)] px-3 py-1.5 text-[0.82rem] font-medium text-[var(--harf-accent-ink)] hover:bg-[var(--harf-accent-hover)] cursor-pointer"
              >
                Try Offline Instead
              </button>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  )
}
