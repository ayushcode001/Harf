import { FileImage, ShieldAlert, Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import type { HealthResponse, OcrProvider, PreprocessingVariant } from '@/types/api'

interface PageUploadProps {
  file: File | null
  previewUrl: string | null
  provider: OcrProvider
  preprocessing: PreprocessingVariant
  loading: boolean
  health: HealthResponse | null
  onFileSelect: (file: File | null) => void
  onProviderChange: (provider: OcrProvider) => void
  onPreprocessingChange: (variant: PreprocessingVariant) => void
  onExtract: () => void
}

const ACCEPTED_TYPES = ['image/png', 'image/jpeg']

const PREPROCESSING_OPTIONS: Array<{ value: PreprocessingVariant; label: string }> = [
  { value: 'P0', label: 'P0 — Original image' },
  { value: 'P1', label: 'P1 — Grayscale + contrast' },
  { value: 'P2', label: 'P2 — 2× upscale' },
  { value: 'P3', label: 'P3 — 3× upscale + sharpen' },
  { value: 'P4', label: 'P4 — Local threshold' },
  { value: 'P5', label: 'P5 — Auto-deskew' },
]

export function PageUpload({
  file,
  previewUrl,
  provider,
  preprocessing,
  loading,
  health,
  onFileSelect,
  onProviderChange,
  onPreprocessingChange,
  onExtract,
}: PageUploadProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [validationError, setValidationError] = useState<string | null>(null)
  const [dragging, setDragging] = useState(false)

  const maxBytes = health?.ocr_max_file_bytes ?? 10 * 1024 * 1024
  const docAiReady = Boolean(health?.doc_ai_ocr_enabled)
  const tessReady = Boolean(health?.tesseract_available && health?.tesseract_urdu_ready)

  const handleCandidate = (candidate: File | null) => {
    setValidationError(null)
    if (!candidate) {
      onFileSelect(null)
      return
    }
    if (!ACCEPTED_TYPES.includes(candidate.type)) {
      setValidationError('Unsupported file type. Please choose a PNG or JPEG scan of a single poetry page.')
      return
    }
    if (candidate.size > maxBytes) {
      const mb = (maxBytes / (1024 * 1024)).toFixed(0)
      setValidationError(`Image exceeds the ${mb} MB upload limit.`)
      return
    }
    onFileSelect(candidate)
  }

  return (
    <section aria-labelledby="harf-page-upload-title" className="pt-8">
      <div className="mb-5">
        <h2
          id="harf-page-upload-title"
          className="font-roman text-[1.45rem] font-normal text-[var(--harf-ink)] m-0"
        >
          Single-page recognition
        </h2>
        <p className="mt-1.5 text-[0.9rem] leading-relaxed text-[var(--harf-ink-secondary)]">
          Upload one scanned Urdu poetry page (PNG or JPEG). Extract Urdu text explicitly, inspect and edit any recognition errors, then transliterate into Devanagari and Roman Urdu.
        </p>
      </div>

      <div
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragging(false)
          handleCandidate(e.dataTransfer.files[0] ?? null)
        }}
        className={`rounded border border-dashed p-5 transition-colors ${
          dragging
            ? 'border-[var(--harf-accent)] bg-[var(--harf-accent-soft)]'
            : 'border-[var(--harf-rule)] bg-[var(--harf-surface-elevated)]'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept="image/png,image/jpeg,.png,.jpg,.jpeg"
          onChange={(e) => handleCandidate(e.target.files?.[0] ?? null)}
          className="sr-only"
          id="harf-page-file-input"
        />

        {!file || !previewUrl ? (
          <div className="flex flex-col items-center justify-center py-8 text-center">
            <FileImage className="h-7 w-7 text-[var(--harf-ink-secondary)]" aria-hidden="true" />
            <p className="mt-3 text-[0.9375rem] text-[var(--harf-ink)]">
              Drop a PNG or JPEG poetry page here
            </p>
            <p className="mt-1 text-[0.8125rem] text-[var(--harf-ink-secondary)]">
              Max {(maxBytes / (1024 * 1024)).toFixed(0)} MB · Single page only · Nothing is uploaded until you click Extract Urdu
            </p>
            <button
              type="button"
              onClick={() => inputRef.current?.click()}
              className="harf-btn harf-interactive mt-4 inline-flex items-center gap-2 rounded border border-[var(--harf-rule)] bg-[var(--harf-bg)] px-4 py-2 text-[0.875rem] text-[var(--harf-ink)] hover:border-[var(--harf-accent)] cursor-pointer"
            >
              <Upload className="h-4 w-4" aria-hidden="true" />
              <span>Choose page image</span>
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-[200px_1fr] items-start">
            <div className="overflow-hidden rounded border border-[var(--harf-rule)] bg-[var(--harf-surface)]">
              <img
                src={previewUrl}
                alt={`Preview of ${file.name}`}
                className="block w-full max-h-[300px] object-contain"
              />
            </div>

            <div className="flex flex-col gap-3 min-w-0">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="m-0 truncate text-[0.9375rem] font-medium text-[var(--harf-ink)]">
                    {file.name}
                  </p>
                  <p className="m-0 mt-0.5 font-mono-label text-[0.75rem] text-[var(--harf-ink-secondary)]">
                    {file.type} · {(file.size / 1024).toFixed(1)} KB
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    if (inputRef.current) inputRef.current.value = ''
                    handleCandidate(null)
                  }}
                  className="harf-btn harf-interactive shrink-0 rounded border border-[var(--harf-rule)] bg-transparent px-2.5 py-1 text-[0.75rem] text-[var(--harf-ink-secondary)] hover:text-[var(--harf-ink)] cursor-pointer"
                >
                  Change image
                </button>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className="flex flex-col gap-1 text-[0.8125rem] text-[var(--harf-ink-secondary)]">
                  <span>OCR Engine</span>
                  <select
                    value={provider}
                    onChange={(e) => onProviderChange(e.target.value as OcrProvider)}
                    className="harf-interactive rounded border border-[var(--harf-rule)] bg-[var(--harf-bg)] px-2.5 py-2 text-[0.875rem] text-[var(--harf-ink)]"
                  >
                    <option value="sarvam_doc_ai" disabled={!docAiReady}>
                      Sarvam Document AI {docAiReady ? '(~₹0.50/page)' : '(Disabled on server)'}
                    </option>
                    <option value="tesseract_local" disabled={!tessReady}>
                      Tesseract Local Urdu {tessReady ? '(Offline, free)' : '(Unavailable)'}
                    </option>
                  </select>
                </label>

                <label className="flex flex-col gap-1 text-[0.8125rem] text-[var(--harf-ink-secondary)]">
                  <span>Preprocessing</span>
                  <select
                    value={preprocessing}
                    onChange={(e) => onPreprocessingChange(e.target.value as PreprocessingVariant)}
                    className="harf-interactive rounded border border-[var(--harf-rule)] bg-[var(--harf-bg)] px-2.5 py-2 text-[0.875rem] text-[var(--harf-ink)]"
                  >
                    {PREPROCESSING_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              {provider === 'sarvam_doc_ai' ? (
                <p className="m-0 flex items-start gap-2 rounded border border-[var(--harf-rule)] bg-[var(--harf-surface)] px-3 py-2 text-[0.78rem] leading-relaxed text-[var(--harf-ink-secondary)]">
                  <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--harf-warn)]" aria-hidden="true" />
                  <span>
                    Selecting Sarvam Document AI sends this page image to Sarvam&apos;s server-side OCR API when you click Extract Urdu. Do not upload restricted material without permission.
                  </span>
                </p>
              ) : null}

              <div className="pt-1 flex items-center gap-3">
                <button
                  type="button"
                  disabled={loading || (provider === 'sarvam_doc_ai' ? !docAiReady : !tessReady)}
                  onClick={onExtract}
                  className="harf-btn harf-interactive inline-flex items-center justify-center rounded bg-[var(--harf-accent)] px-5 py-2.5 text-[0.875rem] font-medium text-[var(--harf-accent-ink)] hover:bg-[var(--harf-accent-hover)] disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
                >
                  {loading ? 'Extracting Urdu…' : 'Extract Urdu'}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>

      {validationError ? (
        <p role="alert" className="mt-3 text-[0.875rem] text-[var(--harf-error)]">
          {validationError}
        </p>
      ) : null}
    </section>
  )
}
