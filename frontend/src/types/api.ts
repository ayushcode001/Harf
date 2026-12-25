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
  max_transliterate_chars: number
  max_transliterate_lines: number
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
