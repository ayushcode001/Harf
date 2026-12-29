import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, fetchHealth, postTransliterate, streamTransliterate } from '@/services/api'
import type {
  HealthResponse,
  StreamSherUnit,
  TransliterateMode,
  TransliterateResponse,
} from '@/types/api'

const REQUEST_TIMEOUT_MS = 45_000

export interface TransliterationErrorState {
  message: string
  canRetryOffline: boolean
  status?: number
}

export function useTransliteration() {
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [healthError, setHealthError] = useState<string | null>(null)
  const [result, setResult] = useState<TransliterateResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [progressMessage, setProgressMessage] = useState<string | null>(null)
  const [partialUnits, setPartialUnits] = useState<StreamSherUnit[]>([])
  const [error, setError] = useState<TransliterationErrorState | null>(null)
  const [activeMode, setActiveMode] = useState<TransliterateMode>('offline')

  const abortRef = useRef<AbortController | null>(null)
  const requestIdRef = useRef(0)
  const loadingRef = useRef(false)

  useEffect(() => {
    const controller = new AbortController()
    fetchHealth(controller.signal)
      .then((h) => {
        setHealth(h)
        setHealthError(null)
      })
      .catch((err: unknown) => {
        if ((err as Error).name === 'AbortError') return
        setHealthError('Backend unavailable. Start the FastAPI server on port 8000 to transliterate.')
      })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    return () => {
      abortRef.current?.abort()
    }
  }, [])

  const cancel = useCallback(() => {
    requestIdRef.current += 1
    abortRef.current?.abort()
    abortRef.current = null
    loadingRef.current = false
    setLoading(false)
    setProgressMessage(null)
    setPartialUnits([])
  }, [])

  const submit = useCallback(
    async (text: string, mode: TransliterateMode) => {
      // Prevent duplicate concurrent submissions
      if (loadingRef.current) return
      const trimmed = text.trim()
      if (!trimmed) {
        setError({ message: 'Enter Urdu poetry before transliterating.', canRetryOffline: false })
        return
      }

      abortRef.current?.abort()
      const controller = new AbortController()
      abortRef.current = controller
      const myId = requestIdRef.current + 1
      requestIdRef.current = myId
      loadingRef.current = true
      setLoading(true)
      setError(null)
      setProgressMessage(null)
      setPartialUnits([])
      setActiveMode(mode)

      const timer = window.setTimeout(() => controller.abort('timeout'), REQUEST_TIMEOUT_MS)
      try {
        const useStream = mode === 'hybrid' && health?.hybrid_strategy === 'model_first_a3'
        let data: TransliterateResponse | null = null
        if (useStream) {
          data = await streamTransliterate(
            { text, mode, include_diagnostics: true },
            (ev) => {
              if (requestIdRef.current !== myId) return
              if (ev.event === 'progress') {
                setProgressMessage(ev.message)
              } else if (ev.event === 'sher') {
                setPartialUnits((prev) => {
                  const next = [...prev.filter((u) => u.unit_index !== ev.unit.unit_index), ev.unit]
                  next.sort((a, b) => a.unit_index - b.unit_index)
                  return next
                })
              } else if (ev.event === 'error') {
                setError({ message: ev.detail, canRetryOffline: true })
              }
            },
            controller.signal,
          )
        }
        if (!data) {
          data = await postTransliterate(
            {
              text,
              mode,
              include_diagnostics: true,
            },
            controller.signal,
          )
        }
        if (requestIdRef.current !== myId) return // Drop stale response
        setResult(data)
        setProgressMessage(null)
        setPartialUnits([])
      } catch (err: unknown) {
      if (requestIdRef.current !== myId) return
      if (err instanceof ApiError) {
        if (err.status === 503) {
          setError({
            status: 503,
            message:
              'Live AI inference is disabled or unconfigured on this server. Run offline mode or enable ALLOW_LIVE_INFERENCE on the backend.',
            canRetryOffline: mode !== 'offline',
          })
        } else if (err.status === 422) {
          setError({
            status: 422,
            message: err.detail,
            canRetryOffline: false,
          })
        } else {
          setError({
            status: err.status,
            message: err.detail,
            canRetryOffline: mode !== 'offline',
          })
        }
      } else if ((err as Error)?.name === 'AbortError') {
        const timedOut = controller.signal.reason === 'timeout'
        setError({
          message: timedOut
            ? 'Request timed out after 45 seconds. Retry or switch to offline mode.'
            : 'Request cancelled.',
          canRetryOffline: mode !== 'offline',
        })
      } else {
        setError({
          message:
            'Could not reach the Harf backend. Confirm FastAPI is running on port 8000 and try again.',
          canRetryOffline: false,
        })
      }
    } finally {
      window.clearTimeout(timer)
      if (requestIdRef.current === myId) {
        loadingRef.current = false
        setLoading(false)
        setProgressMessage(null)
        abortRef.current = null
      }
    }
  }, [health?.hybrid_strategy])

  const clearResult = useCallback(() => {
    setResult(null)
    setError(null)
    setProgressMessage(null)
    setPartialUnits([])
  }, [])

  return {
    health,
    healthError,
    result,
    loading,
    progressMessage,
    partialUnits,
    error,
    activeMode,
    submit,
    cancel,
    clearResult,
  }
}
