import { Moon, Sun } from 'lucide-react'

interface AppHeaderProps {
  resolvedTheme: 'light' | 'dark'
  workspace?: 'text' | 'page'
  onWorkspaceChange?: (next: 'text' | 'page') => void
  onToggleTheme: () => void
  onResetHome?: () => void
}

export function AppHeader({
  resolvedTheme,
  workspace = 'text',
  onWorkspaceChange,
  onToggleTheme,
  onResetHome,
}: AppHeaderProps) {
  const nextLabel = resolvedTheme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'

  return (
    <header className="flex items-center justify-between gap-4 border-b border-[var(--harf-rule)] pb-4">
      <div className="flex items-baseline gap-3 min-w-0">
        {onResetHome ? (
          <button
            type="button"
            onClick={onResetHome}
            className="harf-btn harf-interactive flex items-baseline gap-3 text-left cursor-pointer border-0 bg-transparent p-0"
            aria-label="Harf home — edit input"
          >
            <span
              translate="no"
              className="font-roman text-[1.75rem] font-medium leading-none tracking-[0.01em] text-[var(--harf-ink)]"
            >
              Harf
            </span>
            <span
              dir="rtl"
              lang="ur"
              translate="no"
              className="font-nastaliq text-[1.45rem] leading-[1.85] text-[var(--harf-accent)]"
            >
              حرف
            </span>
          </button>
        ) : (
          <h1 className="flex items-baseline gap-3 m-0">
            <span
              translate="no"
              className="font-roman text-[1.75rem] font-medium leading-none tracking-[0.01em] text-[var(--harf-ink)]"
            >
              Harf
            </span>
            <span
              dir="rtl"
              lang="ur"
              translate="no"
              className="font-nastaliq text-[1.45rem] leading-[1.85] text-[var(--harf-accent)]"
            >
              حرف
            </span>
          </h1>
        )}
      </div>

      {workspace === 'text' && !onResetHome && (
        <div className="folio-verse" translate="no">
          <p lang="hi">ये तवह्हुम का कारख़ाना है<br />याँ वही है जो ऐतबार किया</p>
          <div aria-hidden="true">✦</div>
        </div>
      )}
      <div className="flex items-center gap-3 shrink-0">
        {onWorkspaceChange ? (
          <nav aria-label="Workspace mode" className="inline-flex rounded border border-[var(--harf-rule)] p-0.5">
            <button
              type="button"
              aria-pressed={workspace === 'text'}
              onClick={() => onWorkspaceChange('text')}
              className={`harf-btn harf-interactive rounded-sm px-2.5 py-1 text-[0.78rem] font-medium cursor-pointer ${
                workspace === 'text'
                  ? 'bg-[var(--harf-accent)] text-[var(--harf-accent-ink)]'
                  : 'bg-transparent text-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)]'
              }`}
            >
              Text
            </button>
            <button
              type="button"
              aria-pressed={workspace === 'page'}
              onClick={() => onWorkspaceChange('page')}
              className={`harf-btn harf-interactive rounded-sm px-2.5 py-1 text-[0.78rem] font-medium cursor-pointer ${
                workspace === 'page'
                  ? 'bg-[var(--harf-accent)] text-[var(--harf-accent-ink)]'
                  : 'bg-transparent text-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)]'
              }`}
            >
              Page
            </button>
          </nav>
        ) : null}
        <span className="hidden sm:inline font-roman italic text-[1rem] text-[var(--harf-ink-secondary)]">
          One language. Three scripts.
        </span>
        <button
          type="button"
          onClick={onToggleTheme}
          aria-label={nextLabel}
          title={nextLabel}
          className="harf-btn harf-interactive inline-flex h-9 w-9 items-center justify-center rounded border border-[var(--harf-rule)] bg-transparent text-[var(--harf-ink-secondary)] hover:border-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)] cursor-pointer"
        >
          {resolvedTheme === 'dark' ? (
            <Sun className="h-4 w-4" aria-hidden="true" />
          ) : (
            <Moon className="h-4 w-4" aria-hidden="true" />
          )}
        </button>
      </div>
    </header>
  )
}
