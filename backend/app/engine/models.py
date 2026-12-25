"""Common baseline interface and result schemas for Harf M4."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.ir import SherIR


class TransliterationMethod(StrEnum):
    """Supported baseline and experimental methods."""

    E0 = "e0"
    E1 = "e1"
    E2 = "e2"
    E3A = "e3a"
    E3B = "e3b"


class TransliterationConfig(BaseModel):
    """Configuration controlling a single transliteration run."""

    model_id: str | None = None
    reasoning_effort: str | None = "none"
    max_tokens: int = Field(default=600, gt=0, le=4096)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    offline: bool = False
    allow_live: bool = False
    max_cost_inr: float = Field(default=10.0, ge=0.0)


class TransliterationResult(BaseModel):
    """Uniform output returned across E0–E3b baselines.

    Raw LLM outputs are stored separately from validated outputs so raw model
    quality is never silently disguised by postprocessing.
    """

    source_text: str
    devanagari: str | None = None
    roman: str | None = None
    raw_devanagari: str | None = None
    raw_roman: str | None = None
    raw_model_response: str | None = None
    method: TransliterationMethod
    model_id: str | None = None
    prompt_version: str | None = None
    prompt_checksum: str | None = None
    ir: SherIR | None = None
    unresolved_tokens: list[str] = Field(default_factory=list)
    unknown_tokens: list[str] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    estimated_cost_inr: float = 0.0
    status: str = "ok"
    cached: bool = False
