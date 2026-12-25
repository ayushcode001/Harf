"""Source-aligned intermediate representation (IR) schemas for Harf (M2).

Important invariant:
    Schema validation guarantees structural integrity, exact Unicode code-point
    span alignment, reference consistency, and target-script purity (no
    Perso-Arabic leakage). It does NOT prove linguistic or pronunciation
    correctness.
"""

from __future__ import annotations

import re
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator

# Perso-Arabic script blocks (Arabic, Supplement, Extended-A/B, Presentation Forms).
_PERSO_ARABIC_RE = re.compile(
    r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]"
)


class BoundaryType(StrEnum):
    """Explicit inter-token grammatical/orthographic boundary taxonomy."""

    SPACE = "SPACE"
    COMPOUND = "COMPOUND"
    IZAFAT = "IZAFAT"
    ATF = "ATF"
    UNRESOLVED = "UNRESOLVED"


class BoundaryEvidence(StrEnum):
    """Origin of evidence supporting a token reading or boundary decision."""

    EXPLICIT_MARK = "EXPLICIT_MARK"
    LEXICON = "LEXICON"
    RULE = "RULE"
    CONTEXT_MODEL = "CONTEXT_MODEL"
    PROSODY = "PROSODY"
    HUMAN = "HUMAN"
    UNRESOLVED = "UNRESOLVED"


class DecisionSource(StrEnum):
    """Component responsible for selecting a reading or boundary."""

    EXPLICIT_MARK = "EXPLICIT_MARK"
    LEXICON = "LEXICON"
    RULE = "RULE"
    SARVAM_105B = "SARVAM_105B"
    SARVAM_PRISM = "SARVAM_PRISM"
    TOKEN_FACTORY = "TOKEN_FACTORY"
    HUMAN = "HUMAN"
    NONE = "NONE"


class UncertaintyStatus(StrEnum):
    """Epistemic status for readings and boundaries."""

    CERTAIN = "CERTAIN"
    AMBIGUOUS = "AMBIGUOUS"
    UNRESOLVED = "UNRESOLVED"


class ReviewStatus(StrEnum):
    """Human review lifecycle state."""

    UNREVIEWED = "UNREVIEWED"
    PENDING_HUMAN_REVIEW = "PENDING_HUMAN_REVIEW"
    HUMAN_VERIFIED = "HUMAN_VERIFIED"
    REJECTED = "REJECTED"


class CodePointSpan(BaseModel):
    """Zero-based, half-open Unicode code-point span [start, end) into immutable raw_text.

    Note: Python strings index Unicode code points directly. JavaScript/TypeScript
    frontends MUST convert code-point offsets to UTF-16 code-unit offsets when
    slicing text containing characters outside the BMP (U+10000+).
    """

    start: int = Field(ge=0)
    end: int = Field(gt=0)

    @model_validator(mode="after")
    def _validate_order(self) -> CodePointSpan:
        if self.end <= self.start:
            raise ValueError(f"Invalid span [{self.start}, {self.end}): end must exceed start.")
        return self


class PhonemicFeatures(BaseModel):
    """Structured pronunciation features kept separate from target orthography."""

    short_vowels: list[str] = Field(default_factory=list)
    long_vowels: list[str] = Field(default_factory=list)
    nasalised: bool = False
    nuqta_consonants: list[str] = Field(default_factory=list)
    gemination: bool = False
    aspirated: bool = False
    hamza_hiatus: bool = False
    is_takhallus: bool = False
    # Optional prosodic syllable weights (e.g., ["-", "="]); metre stays optional.
    syllable_weights: list[str] | None = None
    raw_ipa: str | None = None


class ReadingCandidate(BaseModel):
    """One candidate pronunciation reading for a token."""

    candidate_id: str = Field(min_length=1)
    phonemic_reading: str = Field(min_length=1)
    devanagari: str | None = None
    roman: str | None = None
    features: PhonemicFeatures = Field(default_factory=PhonemicFeatures)
    source: DecisionSource = DecisionSource.NONE
    notes: str | None = None

    @model_validator(mode="after")
    def _validate_target_scripts(self) -> ReadingCandidate:
        if self.devanagari is not None and _PERSO_ARABIC_RE.search(self.devanagari):
            raise ValueError(
                "Devanagari candidate output must not contain Perso-Arabic characters."
            )
        if self.roman is not None and _PERSO_ARABIC_RE.search(self.roman):
            raise ValueError("Roman candidate output must not contain Perso-Arabic characters.")
        return self


class SourceToken(BaseModel):
    """One source-aligned token inside an immutable Urdu misra."""

    token_id: str = Field(min_length=1)
    line_id: str = Field(min_length=1)
    span: CodePointSpan
    raw_surface: str = Field(min_length=1)
    lookup_key: str
    is_punctuation: bool = False
    is_written_conjunction: bool = False
    candidate_ids: list[str] = Field(default_factory=list)
    selected_candidate_id: str | None = None
    alternatives: list[str] = Field(default_factory=list)
    evidence: list[BoundaryEvidence] = Field(default_factory=list)
    decision_source: DecisionSource = DecisionSource.NONE
    uncertainty: UncertaintyStatus = UncertaintyStatus.UNRESOLVED
    review_status: ReviewStatus = ReviewStatus.UNREVIEWED


class BoundaryLink(BaseModel):
    """Explicit grammatical/orthographic link between two ordered tokens in the same line."""

    boundary_id: str = Field(min_length=1)
    line_id: str = Field(min_length=1)
    from_token_id: str = Field(min_length=1)
    to_token_id: str = Field(min_length=1)
    boundary_type: BoundaryType = BoundaryType.SPACE
    evidence: list[BoundaryEvidence] = Field(default_factory=list)
    # Preserves traceability to a written standalone conjunction token (e.g., و -> -o-).
    connector_token_id: str | None = None
    surface_span: CodePointSpan | None = None
    decision_source: DecisionSource = DecisionSource.NONE
    uncertainty: UncertaintyStatus = UncertaintyStatus.UNRESOLVED
    review_status: ReviewStatus = ReviewStatus.UNREVIEWED
    notes: str | None = None


class MisraIR(BaseModel):
    """Source-aligned intermediate representation for a single ordered misra (line)."""

    line_id: str = Field(min_length=1)
    raw_text: str
    tokens: list[SourceToken] = Field(default_factory=list)
    boundaries: list[BoundaryLink] = Field(default_factory=list)
    candidates: list[ReadingCandidate] = Field(default_factory=list)
    verified_bahr: str | None = None

    @model_validator(mode="after")
    def _validate_integrity(self) -> MisraIR:
        text_len = len(self.raw_text)

        # Unique candidate IDs
        candidate_map: dict[str, ReadingCandidate] = {}
        for cand in self.candidates:
            if cand.candidate_id in candidate_map:
                raise ValueError(f"Duplicate candidate_id: {cand.candidate_id}")
            candidate_map[cand.candidate_id] = cand

        # Token spans, uniqueness, line ownership, and candidate references
        token_order: dict[str, int] = {}
        for idx, tok in enumerate(self.tokens):
            if tok.token_id in token_order:
                raise ValueError(f"Duplicate token_id: {tok.token_id}")
            if tok.line_id != self.line_id:
                raise ValueError(
                    f"Token {tok.token_id} has line_id={tok.line_id}, expected {self.line_id}."
                )
            if tok.span.end > text_len:
                raise ValueError(
                    f"Token {tok.token_id} span [{tok.span.start}, {tok.span.end}) "
                    f"exceeds raw_text length {text_len}."
                )
            sliced = self.raw_text[tok.span.start : tok.span.end]
            if sliced != tok.raw_surface:
                raise ValueError(
                    f"Token {tok.token_id} surface mismatch: "
                    f"span gives {sliced!r}, raw_surface is {tok.raw_surface!r}."
                )
            for cid in tok.candidate_ids:
                if cid not in candidate_map:
                    raise ValueError(f"Token {tok.token_id} references unknown candidate_id: {cid}")
            if tok.selected_candidate_id is not None:
                if tok.selected_candidate_id not in candidate_map:
                    raise ValueError(
                        f"Token {tok.token_id} selected unknown candidate_id: "
                        f"{tok.selected_candidate_id}"
                    )
                if tok.selected_candidate_id not in tok.candidate_ids:
                    raise ValueError(
                        f"Token {tok.token_id} selected_candidate_id "
                        f"{tok.selected_candidate_id} is not listed in candidate_ids."
                    )
            token_order[tok.token_id] = idx

        # Boundary links must stay strictly inside this misra and follow token order
        seen_boundaries: set[str] = set()
        for link in self.boundaries:
            if link.boundary_id in seen_boundaries:
                raise ValueError(f"Duplicate boundary_id: {link.boundary_id}")
            seen_boundaries.add(link.boundary_id)
            if link.line_id != self.line_id:
                raise ValueError(
                    f"Boundary {link.boundary_id} has line_id={link.line_id}, "
                    f"expected {self.line_id} (cross-line links are forbidden)."
                )
            if link.from_token_id not in token_order:
                raise ValueError(
                    f"Boundary {link.boundary_id} references unknown/cross-line "
                    f"from_token_id: {link.from_token_id}"
                )
            if link.to_token_id not in token_order:
                raise ValueError(
                    f"Boundary {link.boundary_id} references unknown/cross-line "
                    f"to_token_id: {link.to_token_id}"
                )
            if token_order[link.from_token_id] >= token_order[link.to_token_id]:
                raise ValueError(
                    f"Boundary {link.boundary_id} must link tokens in ascending order."
                )
            if link.connector_token_id is not None and link.connector_token_id not in token_order:
                raise ValueError(
                    f"Boundary {link.boundary_id} references unknown connector_token_id: "
                    f"{link.connector_token_id}"
                )
            if link.surface_span is not None and link.surface_span.end > text_len:
                raise ValueError(
                    f"Boundary {link.boundary_id} surface_span exceeds raw_text length {text_len}."
                )

        return self


class SherIR(BaseModel):
    """Couplet container holding ordered misra IR records without mutation."""

    sher_id: str = Field(min_length=1)
    raw_text: str
    lines: list[MisraIR] = Field(min_length=1)
    verified_bahr: str | None = None

    @model_validator(mode="after")
    def _validate_unique_lines_and_roundtrip(self) -> SherIR:
        line_ids = [line.line_id for line in self.lines]
        if len(line_ids) != len(set(line_ids)):
            raise ValueError("Duplicate line_id found in SherIR.")
        if self.reconstruct_raw_text() != self.raw_text:
            raise ValueError("SherIR lines do not round-trip exactly to raw_text.")
        return self

    def reconstruct_raw_text(self) -> str:
        """Reconstruct immutable original text by joining ordered misra raw_text."""
        return "\n".join(line.raw_text for line in self.lines)
