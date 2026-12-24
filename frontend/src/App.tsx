import { BookOpen } from 'lucide-react'
import { cn } from '@/lib/utils'

interface ScriptMark {
  label: string
  value: string
  dir: 'rtl' | 'ltr'
  lang: string
  className: string
}

const SCRIPT_MARKS: ScriptMark[] = [
  {
    label: 'Urdu',
    value: 'حرف',
    dir: 'rtl',
    lang: 'ur',
    className: 'font-nastaliq text-3xl leading-[2.2]',
  },
  {
    label: 'Devanagari',
    value: 'हर्फ़',
    dir: 'ltr',
    lang: 'hi',
    className: 'font-devanagari text-2xl leading-relaxed',
  },
  {
    label: 'Roman Urdu',
    value: 'Harf',
    dir: 'ltr',
    lang: 'ur-Latn',
    className: 'text-2xl tracking-wide leading-relaxed',
  },
]

export function App() {
  return (
    <main className="min-h-screen flex items-center justify-center px-6 py-16">
      <section
        aria-labelledby="harf-title"
        className="w-full max-w-2xl border-t border-b border-[var(--border-muted)] py-12 text-center"
      >
        <p className="inline-flex items-center gap-2 text-xs uppercase tracking-[0.25em] text-[var(--accent-burgundy)] mb-8">
          <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
          Milestone 0 · Environment Ready
        </p>

        <div className="flex flex-wrap items-end justify-center gap-10 mb-8">
          {SCRIPT_MARKS.map((mark) => (
            <div key={mark.label} className="flex flex-col items-center">
              <span dir={mark.dir} lang={mark.lang} className={cn(mark.className)}>
                {mark.value}
              </span>
              <span className="text-xs uppercase tracking-[0.18em] opacity-60 mt-1">
                {mark.label}
              </span>
            </div>
          ))}
        </div>

        <h1 id="harf-title" className="text-3xl font-normal tracking-wide mb-3">
          One language. Three scripts.
        </h1>
        <p className="text-lg opacity-80 max-w-lg mx-auto leading-relaxed">
          Context-aware Urdu poetry transliteration into Devanagari and Roman Urdu.
          Core transliteration engine scheduled for M5; reading interface scheduled for M7.
        </p>
      </section>
    </main>
  )
}

export default App
