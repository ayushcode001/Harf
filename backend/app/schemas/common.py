"""Shared Pydantic schemas for API responses and usage accounting."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Response payload for the backend health endpoint."""

    status: Literal["ok"] = "ok"
    service: str = "Harf"
    version: str = "0.1.0"
    environment: str
    sarvam_configured: bool
    live_inference_enabled: bool = False
    default_model: str
    hybrid_model: str = "deepseekv4.1-flash-1017"
    hybrid_strategy: Literal["legacy_hybrid", "model_first_a3"] = "legacy_hybrid"
    max_transliterate_chars: int = 2000
    max_transliterate_lines: int = 20
    doc_ai_ocr_enabled: bool = False
    tesseract_available: bool = False
    tesseract_urdu_ready: bool = False
    ocr_max_file_bytes: int = 10 * 1024 * 1024


class UsageRecord(BaseModel):
    """Lightweight accounting record for a single external API call.

    Private input poetry text is intentionally excluded by default.
    """

    provider: str
    model_id: str
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    estimated_cost_inr: float | None = Field(default=None, ge=0.0)
    timestamp: datetime
    experiment_id: str = "unspecified"
    success: bool
    latency_ms: float = Field(default=0.0, ge=0.0)
    error_type: str | None = None
