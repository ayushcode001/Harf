import type {
  HealthResponse,
  OcrDocument,
  OcrProvider,
  PageTransliterateRequest,
  PageTransliterateResponse,
  PreprocessingVariant,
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
