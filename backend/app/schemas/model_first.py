"""Compact Pydantic v2 schemas for the experimental Model-First architecture (A1–A7).

Strictly isolated behind experimental runners/flags. Never alters A0 production IR,
lexicon databases, or existing API responses.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class ArchitectureId(StrEnum):
    """Controlled architecture ablation identifiers."""

    A0 = "A0"  # Frozen production hybrid pipeline
    A1 = "A1"  # Direct zero-shot dual-script transliteration
    A2 = "A2"  # Expert linguistic system prompt without examples
    A3 = "A3"  # Complete ghazal context with sher-level generation
    A4 = "A4"  # Model-generated vocalised Urdu + boundaries -> deterministic renderers
    A5 = "A5"  # Model-generated source-aligned Deva & Roman (no closed candidate list)
    A6 = "A6"  # A5 + targeted linguistic verification/repair pass
    A7 = "A7"  # Best preceding architecture + permission-cleared contrastive examples


class ModelFirstBoundary(StrEnum):
    """Compact boundary code after a span within the same line."""

    SPACE = "S"
    COMPOUND = "C"
    IZAFAT = "I"
    ATF = "A"
    UNRESOLVED = "U"
    END = "E"


class UncertaintyLevel(StrEnum):
    CERTAIN = "certain"
    AMBIGUOUS = "ambiguous"
    UNRESOLVED = "unresolved"


class ModelFirstSpanItem(BaseModel):
    """One compact source-aligned linguistic reconstruction unit.

    Supports 1:1, 1:many (merged OCR word split into multiple items sharing `src_span`),
    and many:1 (broken OCR suffix merged under one `src_span`) without mutating raw Urdu.
    """

    id: str = Field(min_length=1, max_length=24)
    src_span: tuple[int, int]
    src_text: str
    urdu_corr: str | None = None
    voc: str | None = None
    deva: str
    roman: str
    bnd: ModelFirstBoundary = ModelFirstBoundary.SPACE
    morph: str | None = None
    ev: str = "context"
    unc: UncertaintyLevel = UncertaintyLevel.CERTAIN
    prov: str = "model_first"


class ValidationIssue(BaseModel):
    """Structured deterministic validator finding tied to an optional span/line."""

    code: str
    severity: Literal["error", "warning"]
    line_id: str | None = None
    span_id: str | None = None
    detail: str


class ModelFirstLineResult(BaseModel):
    """Reconstructed output for one immutable source misra."""

    line_id: str
    original: str
    devanagari: str
    roman: str
    items: list[ModelFirstSpanItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    unresolved: list[str] = Field(default_factory=list)


class ModelFirstResult(BaseModel):
    """Complete result from one experimental A0–A7 architecture run."""

    architecture: ArchitectureId
    model_id: str | None = None
    prompt_version: str | None = None
    original: str
    devanagari: str
    roman: str
    lines: list[ModelFirstLineResult] = Field(default_factory=list)
    status: Literal["complete", "partial", "failed"] = "complete"
    validation_issues: list[ValidationIssue] = Field(default_factory=list)
    repair_attempts: int = 0
    unresolved_spans: list[str] = Field(default_factory=list)
    api_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    latency_ms: float = 0.0
    estimated_cost_inr: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


# Compact JSON Schemas (short keys reduce truncation risk vs verbose nested IR objects).
DUAL_SCRIPT_RESPONSE_FORMAT: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "harf_mf_dual",
        "schema": {
            "type": "object",
            "properties": {
                "lines": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "d": {"type": "string"},
                            "r": {"type": "string"},
                        },
                        "required": ["d", "r"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["lines"],
            "additionalProperties": False,
        },
    },
}

A4_VOCALISED_RESPONSE_FORMAT: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "harf_mf_a4_voc",
        "schema": {
            "type": "object",
            "properties": {
                "lines": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "t": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "s": {"type": "string"},
                                        "v": {"type": "string"},
                                        "b": {
                                            "type": "string",
                                            "enum": ["S", "C", "I", "A", "U", "E"],
                                        },
                                        "c": {"type": "string"},
                                        "u": {
                                            "type": "string",
                                            "enum": ["certain", "ambiguous", "unresolved"],
                                        },
                                    },
                                    "required": ["s", "v", "b"],
                                    "additionalProperties": False,
                                },
                            },
                        },
                        "required": ["id", "t"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["lines"],
            "additionalProperties": False,
        },
    },
}

A5_ALIGNED_RESPONSE_FORMAT: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "harf_mf_a5_aligned",
        "schema": {
            "type": "object",
            "properties": {
                "lines": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "items": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "i": {"type": "string"},
                                        "s": {"type": "string"},
                                        "c": {"type": "string"},
                                        "v": {"type": "string"},
                                        "d": {"type": "string"},
                                        "r": {"type": "string"},
                                        "b": {
                                            "type": "string",
                                            "enum": ["S", "C", "I", "A", "U", "E"],
                                        },
                                        "m": {"type": "string"},
                                        "e": {"type": "string"},
                                        "u": {
                                            "type": "string",
                                            "enum": ["certain", "ambiguous", "unresolved"],
                                        },
                                    },
                                    "required": ["i", "s", "d", "r", "b"],
                                    "additionalProperties": False,
                                },
                            },
                        },
                        "required": ["id", "items"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["lines"],
            "additionalProperties": False,
        },
    },
}

A6_VERIFY_RESPONSE_FORMAT: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "harf_mf_a6_edits",
        "schema": {
            "type": "object",
            "properties": {
                "edits": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "line_id": {"type": "string"},
                            "i": {"type": "string"},
                            "d": {"type": "string"},
                            "r": {"type": "string"},
                            "b": {
                                "type": "string",
                                "enum": ["S", "C", "I", "A", "U", "E"],
                            },
                            "v": {"type": "string"},
                            "c": {"type": "string"},
                            "e": {"type": "string"},
                            "u": {
                                "type": "string",
                                "enum": ["certain", "ambiguous", "unresolved"],
                            },
                        },
                        "required": ["line_id", "i"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["edits"],
            "additionalProperties": False,
        },
    },
}
