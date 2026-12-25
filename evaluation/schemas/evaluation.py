"""Schemas for predictions, multilayer metrics, error taxonomy, and reports."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.ir import BoundaryLink, BoundaryType, SherIR

REPORT_SCHEMA_VERSION = "1.0.0"


class PredictionStatus(StrEnum):
    """Explicit prediction outcome categories (distinct from missing gold)."""

    OK = "OK"
    ABSTAINED = "ABSTAINED"
    INVALID = "INVALID"
    MISSING = "MISSING"
    UNSUPPORTED = "UNSUPPORTED"


class ErrorCategory(StrEnum):
    """Reusable M3 error taxonomy (E01–E20)."""

    E01_MISSING_SHORT_VOWEL = "E01"
    E02_INCORRECT_SHORT_VOWEL = "E02"
    E03_INCORRECT_VOWEL_LENGTH = "E03"
    E04_INCORRECT_NASALISATION = "E04"
    E05_MISSING_IZAFAT = "E05"
    E06_FALSE_IZAFAT_INSERTION = "E06"
    E07_INCORRECT_COMPOUND_BOUNDARY = "E07"
    E08_INCORRECT_ATF = "E08"
    E09_NUQTA_LOSS = "E09"
    E10_CONSONANT_CONFUSION = "E10"
    E11_RETROFLEX_CONFUSION = "E11"
    E12_ROMAN_DIACRITIC_LOSS = "E12"
    E13_SCRIPT_LEAKAGE = "E13"
    E14_MISSING_TOKEN = "E14"
    E15_HALLUCINATED_TOKEN = "E15"
    E16_WORD_ORDER_CORRUPTION = "E16"
    E17_MISRA_CORRUPTION = "E17"
    E18_UNRESOLVED_PRONUNCIATION = "E18"
    E19_EDITORIAL_CONVENTION_DIFF = "E19"
    E20_AMBIGUOUS_OR_DISPUTED_REF = "E20"


ERROR_DESCRIPTIONS: dict[ErrorCategory, str] = {
    ErrorCategory.E01_MISSING_SHORT_VOWEL: "Missing short vowel",
    ErrorCategory.E02_INCORRECT_SHORT_VOWEL: "Incorrect short vowel",
    ErrorCategory.E03_INCORRECT_VOWEL_LENGTH: "Incorrect vowel length",
    ErrorCategory.E04_INCORRECT_NASALISATION: "Incorrect nasalisation",
    ErrorCategory.E05_MISSING_IZAFAT: "Missing Izafat",
    ErrorCategory.E06_FALSE_IZAFAT_INSERTION: "False Izafat insertion",
    ErrorCategory.E07_INCORRECT_COMPOUND_BOUNDARY: "Incorrect compound boundary",
    ErrorCategory.E08_INCORRECT_ATF: "Incorrect Atf",
    ErrorCategory.E09_NUQTA_LOSS: "Nuqta loss",
    ErrorCategory.E10_CONSONANT_CONFUSION: "Consonant confusion",
    ErrorCategory.E11_RETROFLEX_CONFUSION: "Retroflex confusion",
    ErrorCategory.E12_ROMAN_DIACRITIC_LOSS: "Roman diacritic loss",
    ErrorCategory.E13_SCRIPT_LEAKAGE: "Script leakage",
    ErrorCategory.E14_MISSING_TOKEN: "Missing token",
    ErrorCategory.E15_HALLUCINATED_TOKEN: "Hallucinated token",
    ErrorCategory.E16_WORD_ORDER_CORRUPTION: "Word-order corruption",
    ErrorCategory.E17_MISRA_CORRUPTION: "Misra corruption",
    ErrorCategory.E18_UNRESOLVED_PRONUNCIATION: "Unresolved pronunciation",
    ErrorCategory.E19_EDITORIAL_CONVENTION_DIFF: "Editorial convention difference",
    ErrorCategory.E20_AMBIGUOUS_OR_DISPUTED_REF: "Ambiguous or disputed reference",
}


class MetricValue(BaseModel):
    """Explicit metric result carrying numerator, denominator, and availability."""

    value: float | None = None
    numerator: float | None = None
    denominator: float | None = None
    unit: str = "ratio"
    available: bool = True
    reason: str | None = None


class PredictionItem(BaseModel):
    """One model/baseline prediction aligned to a HarfBench sample_id."""

    sample_id: str = Field(min_length=1)
    status: PredictionStatus = PredictionStatus.OK
    predicted_devanagari: str | None = None
    predicted_roman: str | None = None
    predicted_phonemic: str | None = None
    predicted_boundaries: list[BoundaryLink] = Field(default_factory=list)
    predicted_ir: SherIR | None = None
    notes: str | None = None


class PredictionSet(BaseModel):
    """Collection of predictions for offline evaluation."""

    baseline_id: str = Field(min_length=1)
    model_id: str | None = None
    predictions: list[PredictionItem] = Field(default_factory=list)


class OrthographicMetrics(BaseModel):
    """Layer A — Orthographic fidelity metrics."""

    exact_line_match_devanagari: MetricValue
    exact_line_match_roman: MetricValue
    exact_sher_match_devanagari: MetricValue
    exact_sher_match_roman: MetricValue
    nfc_match_devanagari: MetricValue
    nfc_match_roman: MetricValue
    cer_codepoint_devanagari: MetricValue
    cer_grapheme_devanagari: MetricValue
    cer_codepoint_roman: MetricValue
    cer_grapheme_roman: MetricValue
    wer_devanagari: MetricValue
    wer_roman: MetricValue
    word_accuracy_devanagari: MetricValue
    word_accuracy_roman: MetricValue
    devanagari_script_compliance: MetricValue
    roman_script_compliance: MetricValue
    roman_diacritic_preservation: MetricValue
    nuqta_preservation: MetricValue
    punctuation_preservation: MetricValue


class PhonologicalMetrics(BaseModel):
    """Layer B — Phonological fidelity metrics (only when gold annotations exist)."""

    vowel_sequence_accuracy: MetricValue
    short_vowel_accuracy: MetricValue
    long_vowel_accuracy: MetricValue
    nasalisation_preservation: MetricValue
    consonant_distinction_preservation: MetricValue
    accepted_variant_match_roman: MetricValue
    cross_script_consistency: MetricValue


class BoundaryConfusionMatrix(BaseModel):
    """Row = gold boundary type, Column = predicted boundary type."""

    labels: list[BoundaryType]
    counts: dict[str, dict[str, int]]


class GrammaticalMetrics(BaseModel):
    """Layer C — Source-aligned grammatical boundary metrics."""

    izafat_precision: MetricValue
    izafat_recall: MetricValue
    izafat_selective_recall: MetricValue | None = None
    izafat_f1: MetricValue
    explicit_izafat_preservation: MetricValue
    implicit_izafat_recovery: MetricValue
    false_izafat_insertion_rate: MetricValue
    compound_accuracy: MetricValue
    atf_accuracy: MetricValue
    space_preservation: MetricValue
    unresolved_boundary_rate: MetricValue
    confusion_matrix: BoundaryConfusionMatrix


class StructuralMetrics(BaseModel):
    """Layer D — Structural alignment and integrity metrics."""

    misra_preservation: MetricValue
    sher_preservation: MetricValue
    missing_source_tokens: MetricValue
    added_or_hallucinated_tokens: MetricValue
    duplicated_tokens: MetricValue
    reordered_tokens: MetricValue
    cross_line_connector_leakage: MetricValue
    invalid_candidate_references: MetricValue
    source_span_consistency: MetricValue
    unexpected_script_leakage: MetricValue
    written_conjunction_preservation: MetricValue


class UncertaintyMetrics(BaseModel):
    """Coverage, selective accuracy, and failure-category counts."""

    coverage: MetricValue
    selective_accuracy: MetricValue
    end_to_end_accuracy: MetricValue
    abstained_count: int = 0
    invalid_count: int = 0
    missing_count: int = 0
    unsupported_count: int = 0
    missing_gold_count: int = 0
    disputed_gold_count: int = 0
    unresolved_word_count: int = 0
    unresolved_boundary_count: int = 0


class ErrorOccurrence(BaseModel):
    """Single deterministic error classification record (no private verses required)."""

    sample_id: str
    line_id: str | None = None
    category: ErrorCategory
    detail: str | None = None


class EvaluationConfig(BaseModel):
    """Explicit evaluation switches controlling reproducibility."""

    standard_version: str = "1.0.0-provisional"
    allow_approved_double_vowel_equivalence: bool = False
    allow_approved_retroflex_case_equivalence: bool = False
    allow_kh_gh_nuqta_equivalence: bool = False
    require_human_approved: bool = False
    include_aggregate_only: bool = True


class EvaluationReport(BaseModel):
    """Deterministic machine-readable report (no volatile timestamps inside)."""

    schema_version: str = REPORT_SCHEMA_VERSION
    evaluation_config: EvaluationConfig
    dataset_id: str
    dataset_checksum_sha256: str
    prediction_checksum_sha256: str
    baseline_id: str
    model_id: str | None = None
    evaluation_mode: str
    is_synthetic_run: bool = False
    eligible_examples: int
    excluded_examples: int
    orthographic: OrthographicMetrics
    phonological: PhonologicalMetrics
    grammatical: GrammaticalMetrics
    structural: StructuralMetrics
    uncertainty: UncertaintyMetrics
    error_counts: dict[str, int]
    errors: list[ErrorOccurrence] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    unavailable_metrics: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
