import { Check, Copy } from 'lucide-react'
import { useCallback, useState } from 'react'

interface CopyButtonProps {
  text: string
  label: string
  visibleLabel?: string
}

export function CopyButton({ text, label, visibleLabel = 'Copy' }: CopyButtonProps) {
  const [status, setStatus] = useState<'idle' | 'copied' | 'error'>('idle')

  const handleCopy = useCallback(async () => {
    try {
      if (!navigator.clipboard?.writeText) {
        throw new Error('Clipboard API unavailable')
      }
      await navigator.clipboard.writeText(text)
      setStatus('copied')
    } catch {
      setStatus('error')
    }
    window.setTimeout(() => setStatus('idle'), 1600)
  }, [text])

  return (
    <button
      type="button"
      onClick={() => void handleCopy()}
      aria-label={status === 'copied' ? `${label} copied` : label}
      className="harf-btn harf-interactive inline-flex items-center gap-1.5 rounded px-2 py-1 text-[0.78rem] text-[var(--harf-ink-secondary)] hover:bg-[var(--harf-surface)] hover:text-[var(--harf-ink)] cursor-pointer"
    >
      {status === 'copied' ? (
        <Check className="h-3.5 w-3.5 text-[var(--harf-accent)]" aria-hidden="true" />
      ) : (
        <Copy className="h-3.5 w-3.5" aria-hidden="true" />
      )}
      <span>
        {status === 'copied' ? 'Copied' : status === 'error' ? 'Copy Failed' : visibleLabel}
      </span>
    </button>
  )
}
