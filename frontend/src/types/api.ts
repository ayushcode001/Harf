/** Response payload mirrored from backend `GET /api/health`. */
export interface HealthResponse {
  status: 'ok'
  service: string
  version: string
  environment: string
  sarvam_configured: boolean
  live_inference_enabled: boolean
  default_model: string
  hybrid_model: string
  hybrid_strategy?: 'legacy_hybrid' | 'model_first_a3'
  max_transliterate_chars: number
  max_transliterate_lines: number
  doc_ai_ocr_enabled?: boolean
  tesseract_available?: boolean
  tesseract_urdu_ready?: boolean
  ocr_max_file_bytes?: number
}

export type OcrProvider = 'tesseract_local' | 'sarvam_doc_ai'
export type PreprocessingVariant = 'P0' | 'P1' | 'P2' | 'P3' | 'P4' | 'P5'

export interface OcrBoundingBox {
  x: number
  y: number
  width: number
  height: number
  norm_x1: number | null
  norm_y1: number | null
  norm_x2: number | null
  norm_y2: number | null
}

export interface OcrWarning {
  code: string
  message: string
  severity: 'info' | 'warning' | 'error'
}

export interface OcrLine {
  line_id: string
  text: string
  raw_order: number
  reading_order: number
  bbox: OcrBoundingBox | null
  confidence: number | null
  role: 'poetry_line' | 'title' | 'poet_header' | 'page_number' | 'footer' | 'uncertain'
  couplet_group: number | null
  source_block_id: string | null
}

export interface OcrPage {
  page_index: number
  image_width: number
  image_height: number
  raw_text: string
  reconstructed_text: string
  lines: OcrLine[]
  couplet_groups: string[][]
  excluded_lines: OcrLine[]
  confidence: number | null
  warnings: OcrWarning[]
}

export interface OcrDocument {
  provider: OcrProvider
  status: 'success' | 'partial' | 'failed' | 'disabled'
  language: string
  filename: string
  source_sha256: string
  source_bytes: number
  mime_type: string
  pages: OcrPage[]
  raw_text: string
  reconstructed_text: string
  preprocessing: {
    variant: PreprocessingVariant
    original_width: number
    original_height: number
    output_width: number
    output_height: number
    output_format: string
    output_bytes_len: number
    applied: boolean
    skew_angle_deg: number | null
  } | null
  processing_time_ms: number
  estimated_cost_inr: number | null
  provider_job_id: string | null
  provider_version: string | null
  warnings: OcrWarning[]
  error_code: string | null
  error_message: string | null
}

export interface PageChunkResult {
  chunk_index: number
  start_line: number
  end_line: number
  original: string
  devanagari: string
  roman: string
  status: string
  execution_status: string | null
  warnings: string[]
  unresolved: string[]
  error: string | null
  latency_ms: number
  estimated_cost_inr: number | null
}

export interface PageTransliterateRequest {
  text: string
  mode: 'offline' | 'hybrid'
  verified_bahr?: string | null
  chunk_max_lines?: number
}

export interface PageTransliterateResponse {
  original: string
  devanagari: string
  roman: string
  overall_status: 'complete' | 'partial' | 'failed'
  mode_requested: string
  chunks: PageChunkResult[]
  total_chunks: number
  succeeded_chunks: number
  failed_chunks: number
  total_latency_ms: number
  total_estimated_cost_inr: number | null
  warnings: string[]
}

export type TransliterateMode = 'offline' | 'hybrid' | 'hybrid_prism' | 'diagnostic'

export type BoundaryType = 'SPACE' | 'COMPOUND' | 'IZAFAT' | 'ATF' | 'UNRESOLVED'

export interface TokenSegment {
  kind: 'token'
  token_id: string
  raw_surface: string
  text_deva: string
  text_roman: string
  span_start: number
  span_end: number
  level: string | null
  tier: string | null
  pos: string | null
  etymology: string | null
  decision_source: string
  uncertainty: 'CERTAIN' | 'AMBIGUOUS' | 'UNRESOLVED'
  review_required: boolean
  candidate_count: number
  morph_hints: string[]
}

export interface BoundarySegment {
  kind: 'boundary'
  boundary_id: string
  boundary_type: BoundaryType
  text_deva: string
  text_roman: string
  from_surface: string
  to_surface: string
  evidence: string[]
  decision_source: string
}

export interface PunctuationSegment {
  kind: 'punctuation'
  token_id: string
  text_deva: string
  text_roman: string
}

export type RenderedSegment = TokenSegment | BoundarySegment | PunctuationSegment

export interface DiagnosticLine {
  line_id: string
  original: string
  devanagari: string
  roman: string
  segments: RenderedSegment[]
}

export interface SelectionProvenance {
  trusted_l1: number
  open_l2_tier_a: number
  open_l2_tier_b: number
  model_selected: number
  model_l3: number
  morph_hint: number
  fallback: number
  unresolved: number
  review_required: number
}

export interface TransliterateDiagnostics {
  selection_provenance: SelectionProvenance
  cross_script_issues: string[]
  mwe_matches: Array<{
    span: [number, number]
    evidence_type: string
    pattern: string[]
    provenance: string
  }>
  prosody_check: {
    target_bahr: string
    status: string
    compatible: boolean
    alignment_distance: number
    reason: string | null
  } | null
  lines: DiagnosticLine[]
}

export type ExecutionStatus = 'offline' | 'hybrid_ok' | 'hybrid_degraded' | 'hybrid_failed'

export interface TransliterateMetadata {
  method: string
  execution_status?: ExecutionStatus
  hybrid_strategy?: 'legacy_hybrid' | 'model_first_a3'
  batch_strategy?: string
  annotations_available?: boolean
  cache_hit?: boolean
  cache_hits?: number
  model_id: string | null
  prompt_version: string | null
  latency_ms: number
  api_calls: number
  input_tokens: number
  output_tokens: number
  reasoning_tokens: number
  estimated_cost_inr: number
  compact_status: string
  contrastive_enabled?: boolean
  selection_provenance?: SelectionProvenance
  mwe_matches_count?: number
  cross_script_issues?: string[]
}

export interface StreamSherUnit {
  unit_index: number
  line_indices: number[]
  line_ids: string[]
  urdu_lines: string[]
  deva_lines: string[]
  roman_lines: string[]
  status: string
  cache_hit?: boolean
}

export type StreamEvent =
  | { event: 'progress'; message: string; completed_units: number; total_units: number }
  | { event: 'sher'; unit: StreamSherUnit; completed_units: number; total_units: number }
  | { event: 'complete'; result: TransliterateResponse }
  | { event: 'error'; detail: string }

export interface TransliterateRequest {
  text: string
  mode: TransliterateMode
  include_diagnostics?: boolean
  verified_bahr?: string | null
}

export interface TransliterateResponse {
  original: string
  devanagari: string
  roman: string
  status: 'complete' | 'partial' | string
  warnings: string[]
  unresolved: string[]
  metadata: TransliterateMetadata
  diagnostics: TransliterateDiagnostics | null
}
