"""Typed schemas for Harf M9 OCR extraction and page layout reconstruction."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class OcrProvider(StrEnum):
    """Supported OCR backends."""

    SARVAM_DOC_AI = "sarvam_doc_ai"
    TESSERACT_LOCAL = "tesseract_local"


class PreprocessingVariant(StrEnum):
    """Deterministic image preprocessing variants evaluated in M9."""

    P0 = "P0"  # Original bytes unchanged (re-encoded only if needed by provider).
    P1 = "P1"  # Grayscale + conservative autocontrast.
    P2 = "P2"  # 2x LANCZOS upscale (RGB/L preserved).
    P3 = "P3"  # 3x LANCZOS upscale + conservative unsharp mask.
    P4 = "P4"  # Conservative adaptive/local threshold (Sauvola-like via PIL).
    P5 = "P5"  # Conservative skew detection & deskew (only if measurable skew exists).


class OcrProcessingStatus(StrEnum):
    """Outcome status of an OCR extraction run."""

    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
    DISABLED = "disabled"


BlockRole = Literal[
    "poetry_line",
    "title",
    "poet_header",
    "dedication",
    "page_number",
    "footer",
    "uncertain",
]


class BoundingBox(BaseModel):
    """Axis-aligned bounding box in pixel coordinates and optional normalised [0..1] coords."""

    x: float
    y: float
    width: float = Field(ge=0.0)
    height: float = Field(ge=0.0)
    norm_x1: float | None = Field(default=None, ge=0.0, le=1.0)
    norm_y1: float | None = Field(default=None, ge=0.0, le=1.0)
    norm_x2: float | None = Field(default=None, ge=0.0, le=1.0)
    norm_y2: float | None = Field(default=None, ge=0.0, le=1.0)


class OcrWarning(BaseModel):
    """Structured warning produced during preprocessing, OCR, or layout reconstruction."""

    code: str
    message: str
    severity: Literal["info", "warning", "error"] = "warning"


class OcrWord(BaseModel):
    """Single recognised word with optional provider-supplied confidence."""

    text: str
    bbox: BoundingBox | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class OcrLine(BaseModel):
    """Single recognised text line with order, role, and optional provider confidence."""

    line_id: str
    text: str
    raw_order: int = Field(ge=0)
    reading_order: int = Field(ge=0)
    bbox: BoundingBox | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    words: list[OcrWord] = Field(default_factory=list)
    role: BlockRole = "uncertain"
    couplet_group: int | None = Field(default=None, ge=0)
    source_block_id: str | None = None


class OcrBlock(BaseModel):
    """Provider-native text block preserving raw transcription and layout tag."""

    block_id: str
    text: str
    raw_order: int = Field(ge=0)
    reading_order: int = Field(ge=0)
    layout_tag: str | None = None
    role: BlockRole = "uncertain"
    bbox: BoundingBox | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    lines: list[OcrLine] = Field(default_factory=list)


class PreprocessingResult(BaseModel):
    """Metadata describing the deterministic preprocessing applied to an input page."""

    variant: PreprocessingVariant
    original_width: int = Field(gt=0)
    original_height: int = Field(gt=0)
    output_width: int = Field(gt=0)
    output_height: int = Field(gt=0)
    output_format: str
    output_bytes_len: int = Field(gt=0)
    params: dict[str, Any] = Field(default_factory=dict)
    applied: bool = True
    skew_angle_deg: float | None = None


class OcrPage(BaseModel):
    """Structured OCR output for a single page."""

    page_index: int = Field(default=0, ge=0)
    image_width: int = Field(gt=0)
    image_height: int = Field(gt=0)
    raw_text: str = ""
    reconstructed_text: str = ""
    blocks: list[OcrBlock] = Field(default_factory=list)
    lines: list[OcrLine] = Field(default_factory=list)
    couplet_groups: list[list[str]] = Field(default_factory=list)
    excluded_lines: list[OcrLine] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    warnings: list[OcrWarning] = Field(default_factory=list)


class OcrDocument(BaseModel):
    """Top-level result returned by OCR providers and the `/api/ocr/extract` endpoint."""

    provider: OcrProvider
    status: OcrProcessingStatus
    language: str = "ur-IN"
    filename: str
    source_sha256: str
    source_bytes: int = Field(gt=0)
    mime_type: str
    pages: list[OcrPage] = Field(default_factory=list)
    raw_text: str = ""
    reconstructed_text: str = ""
    preprocessing: PreprocessingResult | None = None
    processing_time_ms: float = Field(default=0.0, ge=0.0)
    estimated_cost_inr: float | None = Field(default=None, ge=0.0)
    provider_job_id: str | None = None
    provider_version: str | None = None
    warnings: list[OcrWarning] = Field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None
    provenance: dict[str, Any] = Field(default_factory=dict)
