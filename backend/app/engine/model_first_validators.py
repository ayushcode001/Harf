"""Deterministic source-alignment, script, connector, and morphology validators for A1–A7.

Zero LLM calls, zero lexicon expansion, zero silent substitution.
"""

from __future__ import annotations

import re

from app.linguistics.renderer import render_vocalised_token
from app.linguistics.roman_normalizer import canonicalize_roman_token
from app.linguistics.unicode_utils import has_explicit_izafat_mark
from app.schemas.model_first import (
    ModelFirstBoundary,
    ModelFirstLineResult,
    ModelFirstSpanItem,
    UncertaintyLevel,
    ValidationIssue,
)

_URDU_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
_DEVA_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_RE = re.compile(r"[A-Za-z\u00C0-\u024F\u1E00-\u1EFF]")

_DUP_IZAFAT_DEVA = re.compile(r"-ए-\s*-ए-|-ए-ए-")
_DUP_IZAFAT_ROM = re.compile(r"-e-\s*-e-|-e-e-", flags=re.IGNORECASE)
_ORPHAN_HYPHEN_START = re.compile(r"(?:^|\s)-(?:[A-Za-z\u0900-\u097F]|$)")
_SEPARATED_INFLECTION_UR = frozenset({"گا", "گی", "گے", "نے", "یں", "وں"})
_BOUNDARY_DEVA = {
    ModelFirstBoundary.SPACE: " ",
    ModelFirstBoundary.COMPOUND: "-",
    ModelFirstBoundary.IZAFAT: "-ए-",
    ModelFirstBoundary.ATF: "-ओ-",
    ModelFirstBoundary.UNRESOLVED: " ",
    ModelFirstBoundary.END: "",
}
_BOUNDARY_ROM = {
    ModelFirstBoundary.SPACE: " ",
    ModelFirstBoundary.COMPOUND: "-",
    ModelFirstBoundary.IZAFAT: "-e-",
    ModelFirstBoundary.ATF: "-o-",
    ModelFirstBoundary.UNRESOLVED: " ",
    ModelFirstBoundary.END: "",
}


def align_spans_in_line(
    raw_line: str,
    slices: list[str],
) -> tuple[list[tuple[int, int]], list[ValidationIssue]]:
    """Map model-emitted slices onto exact immutable half-open code-point spans.

    Supports:
    - 1:1 token slices
    - 1:many (consecutive items sharing the exact same merged source slice)
    - many:1 (a single slice spanning multiple whitespace-separated source fragments)
    """
    issues: list[ValidationIssue] = []
    spans: list[tuple[int, int]] = []
    cursor = 0
    prev_slice = ""
    prev_span = (0, 0)

    for idx, sl in enumerate(slices):
        target = sl.strip()
        if not target:
            issues.append(
                ValidationIssue(
                    code="empty_source_slice",
                    severity="error",
                    span_id=f"t{idx + 1}",
                    detail=f"Item {idx + 1} has an empty source slice.",
                )
            )
            spans.append((cursor, cursor))
            continue

        # Support 1:many explicit split where consecutive items repeat the exact merged token.
        if target == prev_slice and spans:
            spans.append(prev_span)
            continue

        pos = raw_line.find(target, cursor)
        if pos == -1:
            # Check whether it appeared earlier (illegal reordering or duplication).
            earlier = raw_line.find(target, 0)
            if earlier != -1:
                issues.append(
                    ValidationIssue(
                        code="source_order_or_duplicate",
                        severity="error",
                        span_id=f"t{idx + 1}",
                        detail=f"Slice '{target}' appears out of order or duplicated.",
                    )
                )
                spans.append((earlier, earlier + len(target)))
            else:
                issues.append(
                    ValidationIssue(
                        code="unexplained_insertion",
                        severity="error",
                        span_id=f"t{idx + 1}",
                        detail=f"Slice '{target}' does not exist in immutable source line.",
                    )
                )
                spans.append((cursor, cursor))
            prev_slice = target
            prev_span = spans[-1]
            continue

        # Check for unexplained skipped non-punctuation source text between cursor and pos.
        skipped = raw_line[cursor:pos].strip()
        if skipped and any(ch.isalnum() or _URDU_RE.match(ch) for ch in skipped):
            issues.append(
                ValidationIssue(
                    code="unexplained_deletion",
                    severity="error",
                    span_id=f"t{idx + 1}",
                    detail=f"Source text '{skipped}' was omitted before '{target}'.",
                )
            )

        span = (pos, pos + len(target))
        spans.append(span)
        cursor = pos + len(target)
        prev_slice = target
        prev_span = span

    tail = raw_line[cursor:].strip()
    if tail and any(ch.isalnum() or _URDU_RE.match(ch) for ch in tail):
        issues.append(
            ValidationIssue(
                code="unexplained_deletion",
                severity="error",
                detail=f"Trailing source text '{tail}' was omitted.",
            )
        )
    return spans, issues


def assemble_line_from_items(items: list[ModelFirstSpanItem]) -> tuple[str, str]:
    """Deterministically assemble Devanagari and Roman strings from aligned items."""
    deva_parts: list[str] = []
    rom_parts: list[str] = []
    last_idx = len(items) - 1
    for idx, it in enumerate(items):
        deva_parts.append(it.deva)
        rom_parts.append(it.roman)
        if idx < last_idx and it.bnd != ModelFirstBoundary.END:
            deva_parts.append(_BOUNDARY_DEVA[it.bnd])
            rom_parts.append(_BOUNDARY_ROM[it.bnd])
    return "".join(deva_parts).strip(), "".join(rom_parts).strip()


def validate_dual_strings(
    line_id: str,
    original: str,
    deva: str,
    roman: str,
) -> list[ValidationIssue]:
    """Validate script contamination, connector consistency, and hyphen hygiene."""
    issues: list[ValidationIssue] = []
    if not deva.strip():
        issues.append(
            ValidationIssue(
                code="empty_devanagari",
                severity="error",
                line_id=line_id,
                detail="Devanagari output is empty.",
            )
        )
    if not roman.strip():
        issues.append(
            ValidationIssue(
                code="empty_roman",
                severity="error",
                line_id=line_id,
                detail="Roman Urdu output is empty.",
            )
        )
    if _URDU_RE.search(deva) or _LATIN_RE.search(deva):
        issues.append(
            ValidationIssue(
                code="script_contamination_deva",
                severity="error",
                line_id=line_id,
                detail="Devanagari output contains non-Devanagari (Urdu/Latin) letters.",
            )
        )
    if _URDU_RE.search(roman) or _DEVA_RE.search(roman):
        issues.append(
            ValidationIssue(
                code="script_contamination_roman",
                severity="error",
                line_id=line_id,
                detail="Roman output contains non-Latin (Urdu/Devanagari) letters.",
            )
        )
    if deva.count("-ए-") != roman.count("-e-"):
        issues.append(
            ValidationIssue(
                code="izafat_cross_script_mismatch",
                severity="error",
                line_id=line_id,
                detail=(
                    f"Izafat count mismatch: Deva={deva.count('-ए-')}, Rom={roman.count('-e-')}."
                ),
            )
        )
    if deva.count("-ओ-") != roman.count("-o-"):
        issues.append(
            ValidationIssue(
                code="atf_cross_script_mismatch",
                severity="error",
                line_id=line_id,
                detail=f"Atf count mismatch: Deva={deva.count('-ओ-')}, Rom={roman.count('-o-')}.",
            )
        )
    if _DUP_IZAFAT_DEVA.search(deva) or _DUP_IZAFAT_ROM.search(roman):
        issues.append(
            ValidationIssue(
                code="duplicate_izafat_connector",
                severity="error",
                line_id=line_id,
                detail="Duplicate consecutive Izafat connector detected.",
            )
        )
    if _ORPHAN_HYPHEN_START.search(deva) or _ORPHAN_HYPHEN_START.search(roman):
        issues.append(
            ValidationIssue(
                code="leading_orphan_hyphen",
                severity="error",
                line_id=line_id,
                detail="Orphan leading hyphen detected.",
            )
        )
    if ("-ओ-" in deva or "-o-" in roman) and not re.search(r"(?:^|\s)و(?:\s|$)", original):
        # Written standalone و required for Atf.
        issues.append(
            ValidationIssue(
                code="atf_without_written_waw",
                severity="warning",
                line_id=line_id,
                detail="Atf connector emitted without standalone written و in source.",
            )
        )
    return issues


def validate_span_items(line: ModelFirstLineResult) -> list[ValidationIssue]:
    """Run full span-level + rendered-line validation for A4/A5/A6/A7."""
    issues = validate_dual_strings(line.line_id, line.original, line.devanagari, line.roman)
    for it in line.items:
        # Reject leading orphan hyphen inside a single span (e.g. '-گے', '-e-').
        if it.deva.startswith("-") or it.roman.startswith("-"):
            issues.append(
                ValidationIssue(
                    code="malformed_suffix_hyphen",
                    severity="error",
                    line_id=line.line_id,
                    span_id=it.id,
                    detail=f"Span '{it.id}' starts with an orphan hyphen.",
                )
            )
        # Flag suspiciously hyphenated Urdu inflectional endings (`کرے-گا` etc.).
        if it.bnd == ModelFirstBoundary.IZAFAT and it.src_text.strip() in _SEPARATED_INFLECTION_UR:
            issues.append(
                ValidationIssue(
                    code="izafat_on_inflectional_suffix",
                    severity="error",
                    line_id=line.line_id,
                    span_id=it.id,
                    detail=f"Izafat attached to inflectional particle '{it.src_text}'.",
                )
            )
        # Explicit orthographic Izafat warning if model dropped it.
        if has_explicit_izafat_mark(it.src_text) and it.bnd != ModelFirstBoundary.IZAFAT:
            issues.append(
                ValidationIssue(
                    code="explicit_izafat_dropped",
                    severity="warning",
                    line_id=line.line_id,
                    span_id=it.id,
                    detail=f"Source '{it.src_text}' carries explicit Izafat mark.",
                )
            )
        if it.unc == UncertaintyLevel.UNRESOLVED:
            issues.append(
                ValidationIssue(
                    code="unresolved_span",
                    severity="warning",
                    line_id=line.line_id,
                    span_id=it.id,
                    detail=f"Span '{it.id}' ({it.src_text}) marked unresolved by model.",
                )
            )
    return issues


def render_item_from_vocalisation(voc_urdu: str) -> tuple[str, str]:
    """Deterministically render vocalised Urdu into (Devanagari, Roman) for A4."""
    deva, roman_raw = render_vocalised_token(voc_urdu)
    roman = canonicalize_roman_token(roman_raw, source=voc_urdu)
    return deva, roman


def build_repair_prompt_payload(
    original_lines: list[ModelFirstLineResult],
    issues: list[ValidationIssue],
    *,
    ghazal_context: list[str] | None = None,
) -> dict[str, object]:
    """Build targeted repair payload restricted to failing lines/spans and issue codes."""
    failing_line_ids = {iss.line_id for iss in issues if iss.line_id}
    lines_payload = []
    for ln in original_lines:
        if failing_line_ids and ln.line_id not in failing_line_ids:
            continue
        lines_payload.append(
            {
                "id": ln.line_id,
                "urdu": ln.original,
                "items": [
                    {
                        "i": it.id,
                        "s": it.src_text,
                        "d": it.deva,
                        "r": it.roman,
                        "b": it.bnd.value,
                        "u": it.unc.value,
                    }
                    for it in ln.items
                ],
            }
        )
    return {
        "ghazal_context": ghazal_context or [ln.original for ln in original_lines],
        "lines": lines_payload,
        "issues": [iss.model_dump() for iss in issues],
    }
