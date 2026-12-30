import { useCallback, useEffect, useRef, useState } from 'react'
import { ErrorState } from '@/components/ErrorState'
import { LoadingState } from '@/components/LoadingState'
import { EditableTranscription } from '@/features/page/EditableTranscription'
import { PageExport } from '@/features/page/PageExport'
import { PageUpload } from '@/features/page/PageUpload'
import { ApiError, postOcrExtract, postPageTransliterate } from '@/services/api'
import type {
  HealthResponse,
  OcrDocument,
  OcrProvider,
  PageTransliterateResponse,
  PreprocessingVariant,
} from '@/types/api'

interface PageWorkspaceProps {
  initialFile?: File | null
  health: HealthResponse | null
}

export function PageWorkspace({ health, initialFile = null }: PageWorkspaceProps) {
  const [file, setFile] = useState<File | null>(initialFile)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [provider, setProvider] = useState<OcrProvider>('tesseract_local')
  const [providerTouched, setProviderTouched] = useState(false)
  const [preprocessing, setPreprocessing] = useState<PreprocessingVariant>('P0')
  const [extracting, setExtracting] = useState(false)
  const [ocrError, setOcrError] = useState<string | null>(null)
  const [ocrDoc, setOcrDoc] = useState<OcrDocument | null>(null)
  const [editedText, setEditedText] = useState('')

  const [translitMode, setTranslitMode] = useState<'offline' | 'hybrid'>('offline')
  const [modeTouched, setModeTouched] = useState(false)
  const [transliterating, setTransliterating] = useState(false)
  const [translitError, setTranslitError] = useState<string | null>(null)
  const [pageResult, setPageResult] = useState<PageTransliterateResponse | null>(null)

  const abortRef = useRef<AbortController | null>(null)

  const effectiveProvider: OcrProvider = !providerTouched
    ? health?.doc_ai_ocr_enabled
      ? 'sarvam_doc_ai'
      : 'tesseract_local'
    : provider

  const effectiveTranslitMode: 'offline' | 'hybrid' =
    !modeTouched && health?.live_inference_enabled ? 'hybrid' : translitMode

  // Clean up object URL when file changes or component unmounts.
  useEffect(() => {
    if (!file) {
      setPreviewUrl(null)
      return
    }
    const url = URL.createObjectURL(file)
    setPreviewUrl(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  const handleCancel = useCallback(() => {
    abortRef.current?.abort()
    abortRef.current = null
    setExtracting(false)
    setTransliterating(false)
  }, [])

  const handleFileSelect = useCallback((next: File | null) => {
    setFile(next)
    setOcrDoc(null)
    setOcrError(null)
    setPageResult(null)
    setTranslitError(null)
  }, [])

  const handleExtract = useCallback(async () => {
    if (!file) return
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    setExtracting(true)
    setOcrError(null)
    setPageResult(null)
    setTranslitError(null)

    try {
      const doc = await postOcrExtract(
        file,
        { provider: effectiveProvider, preprocessing, psm: 6 },
        controller.signal,
      )
      setOcrDoc(doc)
      setEditedText(doc.reconstructed_text || doc.raw_text)
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return
      const msg = err instanceof ApiError ? err.detail : 'Unable to extract text from this page.'
      setOcrError(msg)
    } finally {
      if (abortRef.current === controller) abortRef.current = null
      setExtracting(false)
    }
  }, [file, effectiveProvider, preprocessing])

  const handleTransliterate = useCallback(
    async (modeOverride?: 'offline' | 'hybrid') => {
      if (!editedText.trim()) return
      const runMode = modeOverride ?? effectiveTranslitMode
      abortRef.current?.abort()
      const controller = new AbortController()
      abortRef.current = controller
      setTransliterating(true)
      setTranslitError(null)

      try {
        const res = await postPageTransliterate(
          { text: editedText, mode: runMode },
          controller.signal,
        )
        setPageResult(res)
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return
        const msg = err instanceof ApiError ? err.detail : 'Unable to transliterate this page.'
        setTranslitError(msg)
      } finally {
        if (abortRef.current === controller) abortRef.current = null
        setTransliterating(false)
      }
    },
    [editedText, effectiveTranslitMode],
  )

  return (
    <div>
      {!ocrDoc ? (
        <>
          <PageUpload
            file={file}
            previewUrl={previewUrl}
            provider={effectiveProvider}
            preprocessing={preprocessing}
            loading={extracting}
            health={health}
            onFileSelect={handleFileSelect}
            onProviderChange={(next) => {
              setProviderTouched(true)
              setProvider(next)
            }}
            onPreprocessingChange={setPreprocessing}
            onExtract={() => void handleExtract()}
          />
          {extracting ? (
            <LoadingState
              modeLabel={effectiveProvider === 'sarvam_doc_ai' ? 'Sarvam Document AI' : 'Tesseract Local'}
              onCancel={handleCancel}
            />
          ) : null}
          {ocrError ? (
            <ErrorState
              message={ocrError}
              canRetryOffline={effectiveProvider === 'sarvam_doc_ai' && Boolean(health?.tesseract_urdu_ready)}
              onRetry={() => void handleExtract()}
              onRetryOffline={() => {
                setProviderTouched(true)
                setProvider('tesseract_local')
                setOcrError(null)
              }}
            />
          ) : null}
        </>
      ) : (
        <>
          <EditableTranscription
            previewUrl={previewUrl}
            ocrDoc={ocrDoc}
            editedText={editedText}
            translitMode={effectiveTranslitMode}
            transliterating={transliterating}
            health={health}
            onTextChange={(next) => {
              setEditedText(next)
              if (pageResult) setPageResult(null)
            }}
            onResetRaw={() => setEditedText(ocrDoc.raw_text)}
            onResetReconstructed={() => setEditedText(ocrDoc.reconstructed_text || ocrDoc.raw_text)}
            onTranslitModeChange={(next) => {
              setModeTouched(true)
              setTranslitMode(next)
            }}
            onTransliterate={() => void handleTransliterate()}
            onStartOver={() => handleFileSelect(null)}
          />

          {transliterating ? (
            <LoadingState
              modeLabel={effectiveTranslitMode === 'hybrid' ? 'AI Hybrid (chunked page)' : 'Offline (chunked page)'}
              onCancel={handleCancel}
            />
          ) : null}

          {translitError ? (
            <ErrorState
              message={translitError}
              canRetryOffline={effectiveTranslitMode === 'hybrid'}
              onRetry={() => void handleTransliterate()}
              onRetryOffline={() => {
                setModeTouched(true)
                setTranslitMode('offline')
                void handleTransliterate('offline')
              }}
            />
          ) : null}

          {pageResult ? (
            <section
              aria-labelledby="harf-page-edition-title"
              className="mt-8 border-t border-[var(--harf-rule)] pt-7"
            >
              <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2
                    id="harf-page-edition-title"
                    className="font-roman text-[1.45rem] font-normal text-[var(--harf-ink)] m-0"
                  >
                    Three-script edition
                  </h2>
                  <p className="m-0 mt-1 font-mono-label text-[0.75rem] text-[var(--harf-ink-secondary)]">
                    {pageResult.succeeded_chunks}/{pageResult.total_chunks} chunks ·{' '}
                    {pageResult.overall_status} · {(pageResult.total_latency_ms / 1000).toFixed(2)}s
                    {pageResult.total_estimated_cost_inr != null
                      ? ` · est. ₹${pageResult.total_estimated_cost_inr.toFixed(4)}`
                      : ''}
                  </p>
                </div>
                <PageExport result={pageResult} sourceFilename={ocrDoc.filename} />
              </div>

              {pageResult.warnings.length > 0 ? (
                <div
                  role="alert"
                  className="mb-5 rounded border border-[var(--harf-warn)] bg-[var(--harf-warn-soft)] px-4 py-3 text-[0.85rem] text-[var(--harf-ink)]"
                >
                  {pageResult.warnings.map((w, i) => (
                    <p key={i} className="m-0">
                      {w}
                    </p>
                  ))}
                </div>
              ) : null}

              <div className="space-y-6">
                {pageResult.chunks.map((chunk) => (
                  <article
                    key={chunk.chunk_index}
                    className="rounded border border-[var(--harf-rule)] bg-[var(--harf-surface-elevated)] p-5"
                  >
                    <div className="mb-3 flex items-center justify-between gap-2 border-b border-[var(--harf-rule)] pb-2">
                      <span className="font-mono-label text-[0.72rem] uppercase tracking-wider text-[var(--harf-ink-secondary)]">
                        Section {chunk.chunk_index + 1} · lines {chunk.start_line + 1}–{chunk.end_line + 1}
                      </span>
                      <span
                        className={`font-mono-label text-[0.72rem] ${
                          chunk.status === 'failed'
                            ? 'text-[var(--harf-error)]'
                            : 'text-[var(--harf-ink-secondary)]'
                        }`}
                      >
                        {chunk.status === 'failed'
                          ? 'Failed'
                          : chunk.execution_status === 'hybrid_ok'
                            ? 'AI Hybrid · Powered by Sarvam Token Factory'
                            : chunk.execution_status === 'hybrid_degraded' ||
                                chunk.execution_status === 'hybrid_failed'
                              ? 'AI Hybrid · Partial result'
                              : 'Offline · Local processing'}
                      </span>
                    </div>

                    <div className="harf-verse-urdu whitespace-pre-line mb-4">{chunk.original}</div>

                    {chunk.error ? (
                      <p className="m-0 text-[0.875rem] text-[var(--harf-error)]">{chunk.error}</p>
                    ) : (
                      <div className="grid grid-cols-1 gap-4 border-t border-[var(--harf-rule)] pt-4 md:grid-cols-2">
                        <div>
                          <p className="m-0 mb-1 font-mono-label text-[0.7rem] uppercase tracking-wider text-[var(--harf-ink-secondary)]">
                            Devanagari
                          </p>
                          <div className="harf-verse-deva whitespace-pre-line">{chunk.devanagari}</div>
                        </div>
                        <div>
                          <p className="m-0 mb-1 font-mono-label text-[0.7rem] uppercase tracking-wider text-[var(--harf-ink-secondary)]">
                            Roman Urdu
                          </p>
                          <div className="harf-verse-roman whitespace-pre-line">{chunk.roman}</div>
                        </div>
                      </div>
                    )}
                  </article>
                ))}
              </div>
            </section>
          ) : null}
        </>
      )}
    </div>
  )
}
