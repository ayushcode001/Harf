import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { App } from '@/App'
import type { HealthResponse, TransliterateResponse } from '@/types/api'

const HEALTH_OFFLINE: HealthResponse = {
  status: 'ok',
  service: 'Harf',
  version: '0.1.0',
  environment: 'test',
  sarvam_configured: true,
  live_inference_enabled: false,
  default_model: 'sarvam-105b',
  hybrid_model: 'deepseekv4.1-flash-1017',
  max_transliterate_chars: 2000,
  max_transliterate_lines: 20,
}

const HEALTH_LIVE: HealthResponse = {
  ...HEALTH_OFFLINE,
  live_inference_enabled: true,
}

const MOCK_RESULT: TransliterateResponse = {
  original: 'کیا وجہ کہیں خوں شدن دل کی پیارے\nدیکھو تو ہو آئینے میں تم جنبش لب کو',
  devanagari:
    'क्या वजह कहें ख़ूँ-शुदन-ए-दिल की पियारे\nदेखो तो हो आईने में तुम जुम्बिश-ए-लब को',
  roman:
    'kyā vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre\ndekho to ho ā.īne meñ tum jumbish-e-lab ko',
  status: 'complete',
  warnings: [],
  unresolved: [],
  metadata: {
    method: 'm6_hybrid',
    model_id: 'deepseekv4.1-flash-1017',
    prompt_version: 'm6_compact_rb_grammar_v1',
    latency_ms: 820,
    api_calls: 2,
    input_tokens: 400,
    output_tokens: 60,
    reasoning_tokens: 0,
    estimated_cost_inr: 0.012,
    compact_status: 'ok',
    contrastive_enabled: true,
    selection_provenance: {
      trusted_l1: 17,
      open_l2_tier_a: 0,
      open_l2_tier_b: 0,
      model_selected: 17,
      model_l3: 0,
      morph_hint: 0,
      fallback: 0,
      unresolved: 0,
      review_required: 0,
    },
  },
  diagnostics: {
    selection_provenance: {
      trusted_l1: 17,
      open_l2_tier_a: 0,
      open_l2_tier_b: 0,
      model_selected: 17,
      model_l3: 0,
      morph_hint: 0,
      fallback: 0,
      unresolved: 0,
      review_required: 0,
    },
    cross_script_issues: [],
    mwe_matches: [],
    prosody_check: null,
    lines: [
      {
        line_id: 'L1',
        original: 'کیا وجہ کہیں خوں شدن دل کی پیارے',
        devanagari: 'क्या वजह कहें ख़ूँ-शुदन-ए-दिल की पियारे',
        roman: 'kyā vaj.h kaheñ ḳhūñ-shudan-e-dil kī piyāre',
        segments: [
          {
            kind: 'token',
            token_id: 'L1_t1',
            raw_surface: 'خوں',
            text_deva: 'ख़ूँ',
            text_roman: 'ḳhūñ',
            span_start: 14,
            span_end: 17,
            level: 'L1',
            tier: 'A',
            pos: 'noun',
            etymology: 'Persian',
            decision_source: 'TOKEN_FACTORY',
            uncertainty: 'CERTAIN',
            review_required: false,
            candidate_count: 1,
            morph_hints: [],
          },
          {
            kind: 'boundary',
            boundary_id: 'L1_b1',
            boundary_type: 'COMPOUND',
            text_deva: '-',
            text_roman: '-',
            from_surface: 'خوں',
            to_surface: 'شدن',
            evidence: ['LEXICON'],
            decision_source: 'LEXICON',
          },
          {
            kind: 'token',
            token_id: 'L1_t2',
            raw_surface: 'شدن',
            text_deva: 'शुदन',
            text_roman: 'shudan',
            span_start: 18,
            span_end: 21,
            level: 'L1',
            tier: 'A',
            pos: 'noun',
            etymology: 'Persian',
            decision_source: 'TOKEN_FACTORY',
            uncertainty: 'AMBIGUOUS',
            review_required: true,
            candidate_count: 2,
            morph_hints: [],
          },
          {
            kind: 'boundary',
            boundary_id: 'L1_b2',
            boundary_type: 'IZAFAT',
            text_deva: '-ए-',
            text_roman: '-e-',
            from_surface: 'شدن',
            to_surface: 'دل',
            evidence: ['CONTEXT_MODEL'],
            decision_source: 'TOKEN_FACTORY',
          },
          {
            kind: 'token',
            token_id: 'L1_t3',
            raw_surface: 'دل',
            text_deva: 'दिल',
            text_roman: 'dil',
            span_start: 22,
            span_end: 24,
            level: 'L1',
            tier: 'A',
            pos: 'noun',
            etymology: 'Persian',
            decision_source: 'TOKEN_FACTORY',
            uncertainty: 'CERTAIN',
            review_required: false,
            candidate_count: 1,
            morph_hints: [],
          },
        ],
      },
      {
        line_id: 'L2',
        original: 'دیکھو تو ہو آئینے میں تم جنبش لب کو',
        devanagari: 'देखो तो हो आईने में तुम जुम्बिश-ए-लब को',
        roman: 'dekho to ho ā.īne meñ tum jumbish-e-lab ko',
        segments: [
          {
            kind: 'token',
            token_id: 'L2_t1',
            raw_surface: 'جنبش',
            text_deva: 'जुम्बिश',
            text_roman: 'jumbish',
            span_start: 25,
            span_end: 29,
            level: 'L1',
            tier: 'A',
            pos: 'noun',
            etymology: 'Persian',
            decision_source: 'TOKEN_FACTORY',
            uncertainty: 'CERTAIN',
            review_required: false,
            candidate_count: 1,
            morph_hints: [],
          },
          {
            kind: 'boundary',
            boundary_id: 'L2_b1',
            boundary_type: 'IZAFAT',
            text_deva: '-ए-',
            text_roman: '-e-',
            from_surface: 'جنبش',
            to_surface: 'لب',
            evidence: ['CONTEXT_MODEL'],
            decision_source: 'TOKEN_FACTORY',
          },
          {
            kind: 'token',
            token_id: 'L2_t2',
            raw_surface: 'لب',
            text_deva: 'लब',
            text_roman: 'lab',
            span_start: 30,
            span_end: 32,
            level: 'L1',
            tier: 'A',
            pos: 'noun',
            etymology: 'Persian',
            decision_source: 'TOKEN_FACTORY',
            uncertainty: 'CERTAIN',
            review_required: false,
            candidate_count: 1,
            morph_hints: [],
          },
        ],
      },
    ],
  },
}

describe('Harf M7 Reading Interface', () => {
  beforeEach(() => {
    window.localStorage.clear()
    document.head.innerHTML = '<meta name="color-scheme" content="light dark" />'
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders RTL Urdu input and never calls transliterate on Try an Example', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(HEALTH_OFFLINE), { status: 200 }),
    )

    render(<App />)
    const textarea = screen.getByRole('textbox')
    expect(textarea).toHaveAttribute('dir', 'rtl')
    expect(textarea).toHaveAttribute('lang', 'ur')

    fireEvent.click(screen.getByRole('button', { name: 'Try an Example' }))
    expect((textarea as HTMLTextAreaElement).value).toContain('جنبش لب')
    expect(fetchMock).toHaveBeenCalledTimes(1) // health only, zero transliterate calls
  })

  it('validates empty submission cleanly', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(HEALTH_OFFLINE), { status: 200 }),
    )
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Transliterate' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter Urdu poetry')
  })

  it('renders stacked and interlinear views, highlights Izafat/compound/uncertain tokens, and copies text', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.assign(navigator, { clipboard: { writeText } })

    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(new Response(JSON.stringify(HEALTH_LIVE), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify(MOCK_RESULT), { status: 200 }))

    render(<App />)
    await screen.findByRole('button', { name: 'AI Hybrid' })
    fireEvent.click(screen.getByRole('button', { name: 'Try an Example' }))
    fireEvent.click(screen.getByRole('button', { name: 'AI Hybrid' }))
    fireEvent.click(screen.getByRole('button', { name: 'Transliterate' }))

    expect(await screen.findByText('Original Urdu')).toBeInTheDocument()
    expect(screen.getByText(/not human-verified/)).toBeInTheDocument()

    // Click connector-only Izafat annotation
    const izBtns = screen.getAllByRole('button', { name: /Recovered Izāfat/ })
    expect(izBtns.length).toBeGreaterThanOrEqual(2)
    fireEvent.click(izBtns[0])
    expect(screen.getByText(/Persian genitive\/modifier connector/)).toBeInTheDocument()

    // Click uncertain token annotation
    const uncBtns = screen.getAllByRole('button', { name: /شدن \(Uncertain\)/ })
    fireEvent.click(uncBtns[0])
    expect(screen.getByText(/Ambiguous \(2 candidate readings\)/)).toBeInTheDocument()

    // Copy Devanagari preserves exact returned string
    fireEvent.click(screen.getByRole('button', { name: 'Copy Devanagari' }))
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(MOCK_RESULT.devanagari))

    // Toggle Interlinear Line-by-Line view
    fireEvent.click(screen.getByRole('button', { name: 'Line-by-Line' }))
    expect(screen.getByText('L1')).toBeInTheDocument()
    expect(screen.getByText('L2')).toBeInTheDocument()

    // Script filter hides Urdu when Roman selected
    fireEvent.click(screen.getByRole('button', { name: 'Roman' }))
    expect(screen.queryByText('क्या वजह')).not.toBeInTheDocument()

    // Toggle Highlights off removes connector buttons
    fireEvent.click(screen.getByRole('button', { name: 'Highlights' }))
    expect(screen.queryAllByRole('button', { name: /Recovered Izāfat/ })).toHaveLength(0)

    // Ensure submitted poetry is NEVER saved to localStorage
    const allStored = Object.keys(window.localStorage)
      .map((k) => window.localStorage.getItem(k) ?? '')
      .join(' ')
    expect(allStored).not.toContain('جنبش')
  })

  it('handles 503 live error with explicit offline retry button and partial status notice', async () => {
    const partialResult: TransliterateResponse = {
      ...MOCK_RESULT,
      status: 'partial',
      unresolved: ['ناشناختہ'],
      metadata: { ...MOCK_RESULT.metadata, model_id: null, method: 'm6_offline' },
    }
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(new Response(JSON.stringify(HEALTH_LIVE), { status: 200 }))
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: 'Live inference disabled.' }), { status: 503 }),
      )
      .mockResolvedValueOnce(new Response(JSON.stringify(partialResult), { status: 200 }))

    render(<App />)
    await screen.findByRole('button', { name: 'AI Hybrid' })
    fireEvent.click(screen.getByRole('button', { name: 'Try an Example' }))
    fireEvent.click(screen.getByRole('button', { name: 'AI Hybrid' }))
    fireEvent.click(screen.getByRole('button', { name: 'Transliterate' }))

    const retryOfflineBtn = await screen.findByRole('button', { name: 'Try Offline Instead' })
    fireEvent.click(retryOfflineBtn)

    expect(await screen.findByText(/1 word not found in the local lexicon/)).toBeInTheDocument()
    expect(screen.getByText('Offline · Local processing · Partial result')).toBeInTheDocument()
    expect(document.body.innerHTML).not.toContain('deepseek')
  })

  it('displays reader-friendly AI Hybrid status without exposing raw model IDs', async () => {
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(new Response(JSON.stringify(HEALTH_LIVE), { status: 200 }))
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ...MOCK_RESULT,
            metadata: { ...MOCK_RESULT.metadata, execution_status: 'hybrid_ok' },
          }),
          { status: 200 },
        ),
      )

    render(<App />)
    await screen.findByRole('button', { name: 'AI Hybrid' })
    expect(
      screen.getByText('AI Hybrid sends the submitted Urdu text to Sarvam AI for contextual transliteration.'),
    ).toBeInTheDocument()
    expect(document.body.innerHTML).not.toContain('deepseek')

    fireEvent.click(screen.getByRole('button', { name: 'Try an Example' }))
    fireEvent.click(screen.getByRole('button', { name: 'Transliterate' }))

    expect(
      await screen.findByText('AI Hybrid · Powered by Sarvam Token Factory'),
    ).toBeInTheDocument()
    expect(document.body.innerHTML).not.toContain('deepseek')
  })

  it('updates theme meta and font-size controls with reset', async () => {
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(new Response(JSON.stringify(HEALTH_OFFLINE), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify(MOCK_RESULT), { status: 200 }))

    render(<App />)
    const themeBtn = screen.getByRole('button', { name: /Switch to (dark|light) theme/ })
    fireEvent.click(themeBtn)
    const meta = document.querySelector('meta[name="color-scheme"]')
    expect(['dark', 'light']).toContain(meta?.getAttribute('content'))

    fireEvent.click(screen.getByRole('button', { name: 'Try an Example' }))
    fireEvent.click(screen.getByRole('button', { name: 'Transliterate' }))
    await screen.findByText('Original Urdu')

    fireEvent.click(screen.getByRole('button', { name: 'Increase text size' }))
    expect(screen.getByText('110%')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Reset text size/ }))
    expect(screen.getByText('100%')).toBeInTheDocument()
  })

  it('defaults to AI Hybrid when live is enabled, respects manual Offline choice, and warns on degraded hybrid', async () => {
    const degraded: TransliterateResponse = {
      ...MOCK_RESULT,
      status: 'partial',
      metadata: {
        ...MOCK_RESULT.metadata,
        execution_status: 'hybrid_degraded',
      },
    }
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(new Response(JSON.stringify(HEALTH_LIVE), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify(degraded), { status: 200 }))

    render(<App />)
    const hybridBtn = await screen.findByRole('button', { name: 'AI Hybrid' })
    await waitFor(() => expect(hybridBtn).toHaveAttribute('aria-pressed', 'true'))

    fireEvent.click(screen.getByRole('button', { name: 'Try an Example' }))
    fireEvent.click(screen.getByRole('button', { name: 'Transliterate' }))

    expect(
      await screen.findByText(/AI Hybrid partially degraded/),
    ).toBeInTheDocument()
    expect(screen.getByText('AI Hybrid · Partial result')).toBeInTheDocument()
    expect(document.body.innerHTML).not.toContain('deepseek')
  })
})

describe('Folio input', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('previews a screenshot in Page without submitting or losing the text draft', async () => {
    vi.stubGlobal('URL', class extends URL {
      static createObjectURL() { return 'blob:preview' }
      static revokeObjectURL() {}
    })
    const request = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(HEALTH_OFFLINE)),
    )
    render(<App />)
    const box = screen.getByRole('textbox')
    fireEvent.change(box, { target: { value: 'اردو' } })
    expect(fireEvent.paste(box, { clipboardData: { files: [] } })).toBe(true)
    const file = new File(['test'], 'shot.png', { type: 'image/png' })
    fireEvent.paste(box, { clipboardData: { files: [file] } })
    await screen.findByAltText('Preview of shot.png')
    fireEvent.click(screen.getByRole('button', { name: 'Text' }))
    expect(screen.getByRole('textbox')).toHaveValue('اردو')
    expect(request).toHaveBeenCalledTimes(1)
  })

  it('keeps unsupported pasted images out of the OCR flow', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(new Response(JSON.stringify(HEALTH_OFFLINE)))
    render(<App />)
    const file = new File(['test'], 'shot.gif', { type: 'image/gif' })
    fireEvent.paste(screen.getByRole('textbox'), { clipboardData: { files: [file] } })
    await screen.findByText(/Unsupported file type/)
    expect(screen.getByRole('textbox')).toBeInTheDocument()
  })
})
