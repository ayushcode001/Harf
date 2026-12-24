/** Response payload mirrored from backend `GET /api/health`. */
export interface HealthResponse {
  status: 'ok'
  service: string
  version: string
  environment: string
  sarvam_configured: boolean
  default_model: string
}
