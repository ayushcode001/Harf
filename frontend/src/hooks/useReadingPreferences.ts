import { useCallback, useEffect, useState } from 'react'

export type ThemeChoice = 'light' | 'dark' | 'system'
export type ScriptFilter = 'all' | 'urdu' | 'deva' | 'roman'
export type ReadingLayout = 'stacked' | 'interlinear'

const STORAGE_KEY_THEME = 'harf:color-scheme'
const STORAGE_KEY_PREFS = 'harf:reading-prefs:v1'

interface StoredPrefs {
  fontScale: number
  scriptFilter: ScriptFilter
  layout: ReadingLayout
  highlightsEnabled: boolean
}

const DEFAULT_PREFS: StoredPrefs = {
  fontScale: 1,
  scriptFilter: 'all',
  layout: 'stacked',
  highlightsEnabled: true,
}

function readStoredPrefs(): StoredPrefs {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY_PREFS)
    if (!raw) return DEFAULT_PREFS
    const parsed = JSON.parse(raw) as Partial<StoredPrefs>
    const scale =
      typeof parsed.fontScale === 'number' && parsed.fontScale >= 0.85 && parsed.fontScale <= 1.35
        ? parsed.fontScale
        : 1
    const scriptFilter: ScriptFilter =
      parsed.scriptFilter === 'all' ||
      parsed.scriptFilter === 'urdu' ||
      parsed.scriptFilter === 'deva' ||
      parsed.scriptFilter === 'roman'
        ? parsed.scriptFilter
        : 'all'
    const layout: ReadingLayout =
      parsed.layout === 'interlinear' ? 'interlinear' : 'stacked'
    const highlightsEnabled =
      typeof parsed.highlightsEnabled === 'boolean' ? parsed.highlightsEnabled : true
    return { fontScale: scale, scriptFilter, layout, highlightsEnabled }
  } catch {
    return DEFAULT_PREFS
  }
}

function getSystemScheme(): 'light' | 'dark' {
  if (typeof window === 'undefined' || !window.matchMedia) return 'light'
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

function readStoredTheme(): 'light' | 'dark' | null {
  try {
    const val = window.localStorage.getItem(STORAGE_KEY_THEME)
    return val === 'light' || val === 'dark' ? val : null
  } catch {
    return null
  }
}

function applyColorSchemeMeta(choice: 'light' | 'dark' | null): void {
  const meta = document.querySelector('meta[name="color-scheme"]')
  if (meta) {
    meta.setAttribute('content', choice ?? 'light dark')
  }
}

/**
 * Persists only harmless UI preferences (NEVER submitted poetry).
 * Follows Modern Web Guidance two-state color-scheme toggle semantics.
 */
export function useReadingPreferences() {
  const [prefs, setPrefs] = useState<StoredPrefs>(() => readStoredPrefs())
  const [storedTheme, setStoredTheme] = useState<'light' | 'dark' | null>(() => readStoredTheme())
  const [systemScheme, setSystemScheme] = useState<'light' | 'dark'>(() => getSystemScheme())

  const resolvedTheme: 'light' | 'dark' = storedTheme ?? systemScheme

  useEffect(() => {
    document.documentElement.style.setProperty('--harf-scale', String(prefs.fontScale))
    try {
      window.localStorage.setItem(STORAGE_KEY_PREFS, JSON.stringify(prefs))
    } catch {
      // Ignore storage quota/blocked errors
    }
  }, [prefs])

  useEffect(() => {
    applyColorSchemeMeta(storedTheme)
  }, [storedTheme])

  useEffect(() => {
    if (!window.matchMedia) return
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const onChange = (e: MediaQueryListEvent) => setSystemScheme(e.matches ? 'dark' : 'light')
    mq.addEventListener('change', onChange)
    const onStorage = (e: StorageEvent) => {
      if (e.key === STORAGE_KEY_THEME) {
        setStoredTheme(e.newValue === 'light' || e.newValue === 'dark' ? e.newValue : null)
      }
    }
    window.addEventListener('storage', onStorage)
    return () => {
      mq.removeEventListener('change', onChange)
      window.removeEventListener('storage', onStorage)
    }
  }, [])

  const toggleTheme = useCallback(() => {
    const target: 'light' | 'dark' = resolvedTheme === 'dark' ? 'light' : 'dark'
    const currentSys = getSystemScheme()
    const nextStored = target === currentSys ? null : target
    setStoredTheme(nextStored)
    try {
      if (nextStored === null) {
        window.localStorage.removeItem(STORAGE_KEY_THEME)
      } else {
        window.localStorage.setItem(STORAGE_KEY_THEME, nextStored)
      }
    } catch {
      // Keep in-memory state even if storage is unavailable
    }
  }, [resolvedTheme])

  const increaseFont = useCallback(() => {
    setPrefs((p) => ({ ...p, fontScale: Math.min(1.35, Number((p.fontScale + 0.1).toFixed(2))) }))
  }, [])

  const decreaseFont = useCallback(() => {
    setPrefs((p) => ({ ...p, fontScale: Math.max(0.85, Number((p.fontScale - 0.1).toFixed(2))) }))
  }, [])

  const resetFont = useCallback(() => {
    setPrefs((p) => ({ ...p, fontScale: 1 }))
  }, [])

  const setScriptFilter = useCallback((scriptFilter: ScriptFilter) => {
    setPrefs((p) => ({ ...p, scriptFilter }))
  }, [])

  const setLayout = useCallback((layout: ReadingLayout) => {
    setPrefs((p) => ({ ...p, layout }))
  }, [])

  const toggleHighlights = useCallback(() => {
    setPrefs((p) => ({ ...p, highlightsEnabled: !p.highlightsEnabled }))
  }, [])

  return {
    prefs,
    resolvedTheme,
    toggleTheme,
    increaseFont,
    decreaseFont,
    resetFont,
    setScriptFilter,
    setLayout,
    toggleHighlights,
  }
}
