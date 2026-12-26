import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { PageWorkspace } from '@/features/page/PageWorkspace'
import type { HealthResponse, OcrDocument, PageTransliterateResponse } from '@/types/api'

const MOCK_HEALTH: HealthResponse = {
  status: 'ok',
  service: 'Harf',
  version: '0.1.0',
  environment: 'test',
  sarvam_configured: true,
  live_inference_enabled: true,
  default_model: 'sarvam-105b',
  hybrid_model: 'deepseekv4.1-flash-1017',
  max_transliterate_chars: 2000,
  max_transliterate_lines: 20,
  doc_ai_ocr_enabled: true,
  tesseract_available: true,
  tesseract_urdu_ready: true,
  ocr_max_file_bytes: 10 * 1024 * 1024,
}

const MOCK_OCR_DOC: OcrDocument = {
  provider: 'sarvam_doc_ai',
  status: 'success',
  language: 'ur-IN',
  filename: 'synthetic_page.png',
  source_sha256: 'abc123',
  source_bytes: 2048,
  mime_type: 'image/png',
  pages: [
    {
      page_index: 0,
      image_width: 800,
      image_height: 400,
      raw_text: 'کیا وجہ کہیں خوں شدن دل کی پیارے\nدیکھو تو ہو آئینے میں تم جنبش لب کو',
      reconstructed_text: 'کیا وجہ کہیں خوں شدن دل کی پیارے\nدیکھو تو ہو آئینے میں تم جنبش لب کو',
      lines: [],
      couplet_groups: [],
      excluded_lines: [],
      confidence: null,
      warnings: [],
    },
  ],
  raw_text: 'کیا وجہ کہیں خوں شدن دل کی پیارے\nدیکھو تو ہو آئینے میں تم جنبش لب کو',
  reconstructed_text: 'کیا وجہ کہیں خوں شدن دل کی پیارے\nدیکھو تو ہو آئینے میں تم جنبش لب کو',
  preprocessing: {
    variant: 'P0',
    original_width: 800,
    original_height: 400,
    output_width: 800,
    output_height: 400,
    output_format: 'PNG',
    output_bytes_len: 2048,
    applied: false,
    skew_angle_deg: null,
  },
  processing_time_ms: 1250,
  estimated_cost_inr: 0.5,
  provider_job_id: 'job-1',
  provider_version: 'doc-ai-parse-v1',
  warnings: [],
  error_code: null,
  error_message: null,
}

const MOCK_PAGE_RESULT: PageTransliterateResponse = {
  original: MOCK_OCR_DOC.raw_text,
  devanagari: 'क्या वजह कहें ख़ूँ-शुदन-ए-दिल की पियारे\nदेखो तो हो आईने में तुम जुम्बिश-ए-लब को',
  roman: 'kyā vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre\ndekho to ho ā.īne meñ tum jumbish-e-lab ko',
  overall_status: 'complete',
  mode_requested: 'hybrid',
  chunks: [
    {
      chunk_index: 0,
      start_line: 0,
      end_line: 1,
      original: MOCK_OCR_DOC.raw_text,
      devanagari: 'क्या वजह कहें ख़ूँ-शुदन-ए-दिल की पियारे\nदेखो तो हो आईने में तुम जुम्बिश-ए-लब को',
      roman: 'kyā vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre\ndekho to ho ā.īne meñ tum jumbish-e-lab ko',
      status: 'complete',
      execution_status: 'hybrid_ok',
      warnings: [],
      unresolved: [],
      error: null,
      latency_ms: 420,
      estimated_cost_inr: 0.08,
    },
  ],
  total_chunks: 1,
  succeeded_chunks: 1,
  failed_chunks: 0,
  total_latency_ms: 420,
  total_estimated_cost_inr: 0.08,
  warnings: [],
}

describe('PageWorkspace', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    localStorage.clear()
    vi.stubGlobal('URL', {
      ...URL,
      createObjectURL: vi.fn(() => 'blob:mock-preview'),
      revokeObjectURL: vi.fn(),
    })
  })

  it('rejects unsupported file types without calling the API', () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    render(<PageWorkspace health={MOCK_HEALTH} />)
    const input = document.querySelector('#harf-page-file-input') as HTMLInputElement
    const badFile = new File(['hello'], 'notes.txt', { type: 'text/plain' })
    fireEvent.change(input, { target: { files: [badFile] } })
    expect(screen.getByRole('alert')).toHaveTextContent(/Unsupported file type/i)
    expect(fetchSpy).not.toHaveBeenCalled()
  })

  it('supports preview, explicit extract, edit/reset, transliterate, and export without storing poetry', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      if (String(url).includes('/api/ocr/extract')) {
        return new Response(JSON.stringify(MOCK_OCR_DOC), { status: 200 })
      }
      return new Response(JSON.stringify(MOCK_PAGE_RESULT), { status: 200 })
    })

    render(<PageWorkspace health={MOCK_HEALTH} />)
    const input = document.querySelector('#harf-page-file-input') as HTMLInputElement
    const pngFile = new File([new Uint8Array([137, 80, 78, 71])], 'synthetic_page.png', {
      type: 'image/png',
    })
    fireEvent.change(input, { target: { files: [pngFile] } })

    // Must NOT auto-upload on selection.
    expect(fetchSpy).not.toHaveBeenCalled()
    expect(screen.getByAltText(/Preview of synthetic_page.png/i)).toBeInTheDocument()

    // Explicit extraction.
    fireEvent.click(screen.getByRole('button', { name: /Extract Urdu/i }))
    const editor = (await screen.findByLabelText(/Editable Urdu/i)) as HTMLTextAreaElement
    expect(editor.value).toBe(MOCK_OCR_DOC.raw_text)

    // Edit & Reset to Raw OCR.
    fireEvent.change(editor, { target: { value: 'edited line' } })
    expect(editor.value).toBe('edited line')
    fireEvent.click(screen.getByRole('button', { name: /Reset to Raw OCR/i }))
    expect(editor.value).toBe(MOCK_OCR_DOC.raw_text)

    // Transliterate page.
    fireEvent.click(screen.getByRole('button', { name: /Transliterate Page/i }))
    await waitFor(() => {
      expect(screen.getByText(/Three-script edition/i)).toBeInTheDocument()
    })
    expect(screen.getByText(/जुम्बिश-ए-लब/i)).toBeInTheDocument()
    expect(screen.getByText(/jumbish-e-lab/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Copy all/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Download .txt/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Printable HTML/i })).toBeInTheDocument()

    // Never persist poetry in localStorage.
    expect(localStorage.length).toBe(0)
  })
})
