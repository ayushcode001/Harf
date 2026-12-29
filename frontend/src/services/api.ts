import type {
  HealthResponse,
  OcrDocument,
  OcrProvider,
  PageTransliterateRequest,
  PageTransliterateResponse,
  PreprocessingVariant,
  StreamEvent,
  TransliterateRequest,
  TransliterateResponse,
} from '@/types/api'

export class ApiError extends Error {
  readonly status: number
  readonly detail: string

  constructor(status: number, detail: string) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

async function readErrorDetail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown }
    if (typeof body.detail === 'string' && body.detail.trim()) {
      return body.detail
    }
  } catch {
    // Fall back to status-based message
  }
  return `Request failed with status ${response.status}.`
}

/**
 * Fetch backend health & capability limits via same-origin `/api/health`.
 * Server credentials are never exposed to the browser.
 */
export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch('/api/health', {
    method: 'GET',
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) {
    throw new ApiError(response.status, await readErrorDetail(response))
  }
  return (await response.json()) as HealthResponse
}

/**
 * Execute Urdu poetry transliteration via `POST /api/transliterate`.
 */
export async function postTransliterate(
  payload: TransliterateRequest,
  signal?: AbortSignal,
): Promise<TransliterateResponse> {
  const response = await fetch('/api/transliterate', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
    },
    body: JSON.stringify(payload),
    signal,
  })
  if (!response.ok) {
    throw new ApiError(response.status, await readErrorDetail(response))
  }
  return (await response.json()) as TransliterateResponse
}

/**
 * Progressive SSE stream via `POST /api/transliterate/stream`.
 * Emits only parsed, validated backend events (never raw JSON fragments).
 */
export async function streamTransliterate(
  payload: TransliterateRequest,
  onEvent: (ev: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<TransliterateResponse | null> {
  const response = await fetch('/api/transliterate/stream', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify(payload),
    signal,
  })
  if (!response.ok) {
    throw new ApiError(response.status, await readErrorDetail(response))
  }
  const body = response.body
  if (!body) {
    return null
  }
  const reader = body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  let finalResult: TransliterateResponse | null = null

  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let sep = buffer.indexOf('\n\n')
      while (sep !== -1) {
        const rawBlock = buffer.slice(0, sep)
        buffer = buffer.slice(sep + 2)
        const dataLines = rawBlock
          .split('\n')
          .filter((ln) => ln.startsWith('data:'))
          .map((ln) => ln.slice(5).trim())
        if (dataLines.length > 0) {
          try {
            const parsed = JSON.parse(dataLines.join('\n')) as StreamEvent
            onEvent(parsed)
            if (parsed.event === 'complete') {
              finalResult = parsed.result
            }
          } catch {
            // Skip malformed SSE frame safely without exposing raw JSON
          }
        }
        sep = buffer.indexOf('\n\n')
      }
    }
  } finally {
    reader.releaseLock()
  }
  return finalResult
}

/**
 * Upload a single PNG/JPEG poetry page for explicit OCR extraction via `POST /api/ocr/extract`.
 */
export async function postOcrExtract(
  file: File,
  options: {
    provider: OcrProvider
    preprocessing: PreprocessingVariant
    psm?: number
  },
  signal?: AbortSignal,
): Promise<OcrDocument> {
  const form = new FormData()
  form.append('file', file)
  form.append('provider', options.provider)
  form.append('preprocessing', options.preprocessing)
  form.append('psm', String(options.psm ?? 6))

  const response = await fetch('/api/ocr/extract', {
    method: 'POST',
    body: form,
    signal,
  })
  if (!response.ok) {
    throw new ApiError(response.status, await readErrorDetail(response))
  }
  return (await response.json()) as OcrDocument
}

/**
 * Transliterate an edited Urdu poetry page in bounded couplet-aware chunks.
 */
export async function postPageTransliterate(
  payload: PageTransliterateRequest,
  signal?: AbortSignal,
): Promise<PageTransliterateResponse> {
  const response = await fetch('/api/page/transliterate', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
    },
    body: JSON.stringify(payload),
    signal,
  })
  if (!response.ok) {
    throw new ApiError(response.status, await readErrorDetail(response))
  }
  return (await response.json()) as PageTransliterateResponse
}
