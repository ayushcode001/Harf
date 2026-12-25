"""Versioned HarfBench dataset schemas compatible with Harf's M2 IR."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, model_validator

from app.schemas.ir import BoundaryLink, MisraIR, SourceToken, UncertaintyStatus

HARFBENCH_SCHEMA_VERSION = "1.0.0"


class HarfBenchReviewStatus(StrEnum):
    """Explicit human review states (supplied != human-verified gold)."""

    UNREVIEWED = "UNREVIEWED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    ACCEPTED = "ACCEPTED"
    ACCEPTED_WITH_VARIANTS = "ACCEPTED_WITH_VARIANTS"
    DISPUTED = "DISPUTED"
    EXCLUDED = "EXCLUDED"


class HarfBenchSplit(StrEnum):
    """Strict poem-level dataset splits."""

    DEVELOPMENT = "development"
    UNASSIGNED = "unassigned"
    HELD_OUT_TEST = "held_out_test"


class PermissionStatus(StrEnum):
    """Rights and redistribution status of a source sample."""

    PUBLIC_DOMAIN = "public_domain"
    SYNTHETIC_PUBLIC = "synthetic_public"
    CLEARED = "cleared"
    PRIVATE_REVIEW_ONLY = "private_review_only"
    UNVERIFIED = "unverified"


class MisraAnnotation(BaseModel):
    """Aligned references and optional IR/boundary annotations for one misra."""

    line_id: str = Field(min_length=1)
    order: int = Field(ge=1)
    raw_urdu: str = Field(min_length=1)
    supplied_devanagari: str | None = None
    supplied_roman: str | None = None
    canonical_devanagari: str | None = None
    canonical_roman: str | None = None
    accepted_devanagari_variants: list[str] = Field(default_factory=list)
    accepted_roman_variants: list[str] = Field(default_factory=list)
    verified_phonemic_reading: str | None = None
    source_paragraphs: list[int] = Field(default_factory=list)
    tokens: list[SourceToken] = Field(default_factory=list)
    boundaries: list[BoundaryLink] = Field(default_factory=list)
    ir: MisraIR | None = None
    review_flags: list[str] = Field(default_factory=list)


class HarfBenchSample(BaseModel):
    """One couplet (sher) record in HarfBench v1.0."""

    schema_version: str = HARFBENCH_SCHEMA_VERSION
    sample_id: str = Field(min_length=1)
    poem_group_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    poet: str | None = None
    work: str | None = None
    source_reference: str | None = None
    source_provenance: str | None = None
    permission_status: PermissionStatus = PermissionStatus.UNVERIFIED
    split: HarfBenchSplit = HarfBenchSplit.UNASSIGNED
    sher_id: str = Field(min_length=1)
    misra_ids: list[str] = Field(min_length=1)
    raw_urdu: str = Field(min_length=1)
    misras: list[MisraAnnotation] = Field(min_length=1)
    supplied_devanagari: str | None = None
    supplied_roman: str | None = None
    canonical_devanagari: str | None = None
    canonical_roman: str | None = None
    accepted_devanagari_variants: list[str] = Field(default_factory=list)
    accepted_roman_variants: list[str] = Field(default_factory=list)
    phonemic_reference: str | None = None
    linguistic_phenomena: list[str] = Field(default_factory=list)
    uncertainty_annotations: list[UncertaintyStatus] = Field(default_factory=list)
    verified_bahr: str | None = None
    annotation_status: HarfBenchReviewStatus = HarfBenchReviewStatus.UNREVIEWED
    reviewer_notes: str | None = None
    review_provenance: str | None = None
    exclusion_reason: str | None = None

    @model_validator(mode="after")
    def _validate_alignment(self) -> HarfBenchSample:
        ordered_ids = [m.line_id for m in self.misras]
        if ordered_ids != self.misra_ids:
            raise ValueError(
                f"Sample {self.sample_id}: misra_ids {self.misra_ids} "
                f"do not match misras order {ordered_ids}."
            )
        if len(ordered_ids) != len(set(ordered_ids)):
            raise ValueError(f"Sample {self.sample_id}: duplicate misra line IDs.")
        reconstructed = "\n".join(m.raw_urdu for m in self.misras)
        if reconstructed != self.raw_urdu:
            raise ValueError(f"Sample {self.sample_id}: misras do not round-trip to raw_urdu.")
        expected_orders = list(range(1, len(self.misras) + 1))
        actual_orders = [m.order for m in self.misras]
        if actual_orders != expected_orders:
            raise ValueError(
                f"Sample {self.sample_id}: misra order values {actual_orders} "
                f"must equal {expected_orders}."
            )
        # Validate M2 IR line boundaries cannot cross lines when IR is attached.
        for m in self.misras:
            if m.ir is not None and m.ir.raw_text != m.raw_urdu:
                raise ValueError(
                    f"Sample {self.sample_id}/{m.line_id}: attached MisraIR raw_text mismatch."
                )
        return self

    @property
    def is_human_approved(self) -> bool:
        """True only when explicitly reviewed and accepted by a human."""
        return self.annotation_status in {
            HarfBenchReviewStatus.ACCEPTED,
            HarfBenchReviewStatus.ACCEPTED_WITH_VARIANTS,
        }


class HarfBenchDataset(BaseModel):
    """Versioned collection of HarfBench samples with provenance metadata."""

    schema_version: str = HARFBENCH_SCHEMA_VERSION
    dataset_id: str = Field(min_length=1)
    standard_version: str = "1.0.0-provisional"
    source_checksum_sha256: str | None = None
    description: str | None = None
    is_synthetic: bool = False
    samples: list[HarfBenchSample] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_unique_ids(self) -> HarfBenchDataset:
        seen_samples: set[str] = set()
        seen_lines: set[str] = set()
        for sample in self.samples:
            if sample.sample_id in seen_samples:
                raise ValueError(f"Duplicate sample_id in dataset: {sample.sample_id}")
            seen_samples.add(sample.sample_id)
            for mid in sample.misra_ids:
                if mid in seen_lines:
                    raise ValueError(f"Duplicate misra line_id in dataset: {mid}")
                seen_lines.add(mid)
        return self
