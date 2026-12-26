"""Cautious poetry layout and reading-order reconstruction from OCR blocks/lines (M9.7).

Preserves every recognised line (never silently drops lines), keeps raw OCR text intact,
separates likely page headers/page numbers/titles/footers using tags + geometry, and groups
poetry lines into couplets only when vertical spacing supports it.
"""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass

from app.ocr.schemas import BlockRole, OcrBlock, OcrLine, OcrWarning

_DIGIT_ONLY_RE = re.compile(r"^[\s\-–—()\[\]\.0-9۰-۹٠-٩]+$")
_DEDICATION_RE = re.compile(r"^\(.{2,60}\)$")
_TAG_ROLE_MAP: dict[str, BlockRole] = {
    "header": "poet_header",
    "running_header": "poet_header",
    "page_header": "poet_header",
    "footer": "footer",
    "page_footer": "footer",
    "page_number": "page_number",
    "page_num": "page_number",
    "title": "title",
    "section_header": "title",
    "heading": "title",
}


@dataclass(frozen=True)
class LayoutResult:
    """Output of cautious poetry layout reconstruction."""

    blocks: list[OcrBlock]
    lines: list[OcrLine]
    excluded_lines: list[OcrLine]
    couplet_groups: list[list[str]]
    reconstructed_text: str
    warnings: list[OcrWarning]


def _classify_role(
    text: str,
    *,
    layout_tag: str | None,
    line_index: int,
    total_lines: int,
    y_norm: float | None,
) -> BlockRole:
    stripped = text.strip()
    if not stripped:
        return "uncertain"
    if layout_tag:
        mapped = _TAG_ROLE_MAP.get(layout_tag.lower().strip())
        if mapped is not None:
            return mapped
    if _DIGIT_ONLY_RE.match(stripped) and (
        line_index == 0
        or line_index == total_lines - 1
        or (y_norm is not None and (y_norm < 0.12 or y_norm > 0.88))
    ):
        return "page_number"
    # Standalone parenthesised dedication line near the top of a page.
    if line_index <= 1 and _DEDICATION_RE.match(stripped):
        return "dedication"
    return "poetry_line"


def _vertical_gaps(lines: list[OcrLine]) -> list[float]:
    gaps: list[float] = []
    for prev, curr in zip(lines, lines[1:], strict=False):
        if prev.bbox is None or curr.bbox is None:
            return []
        gaps.append(curr.bbox.y - (prev.bbox.y + prev.bbox.height))
    return gaps


def reconstruct_poetry_layout(
    blocks: list[OcrBlock],
    *,
    page_height: int,
) -> LayoutResult:
    """Build ordered poetry lines and cautious couplet groups from provider blocks."""
    warnings: list[OcrWarning] = []

    ordered_blocks = sorted(blocks, key=lambda b: (b.reading_order, b.raw_order))
    flattened: list[OcrLine] = []
    line_counter = 0

    for block in ordered_blocks:
        source_lines = block.lines if block.lines else []
        if source_lines:
            for src_line in sorted(source_lines, key=lambda ln: (ln.reading_order, ln.raw_order)):
                text = src_line.text.strip()
                if not text:
                    continue
                y_norm = None
                if src_line.bbox is not None and page_height > 0:
                    y_norm = (
                        src_line.bbox.norm_y1
                        if src_line.bbox.norm_y1 is not None
                        else src_line.bbox.y / page_height
                    )
                flattened.append(
                    src_line.model_copy(
                        update={
                            "line_id": f"L{line_counter + 1:02d}",
                            "text": text,
                            "reading_order": line_counter,
                            "source_block_id": block.block_id,
                            "role": "uncertain",
                        }
                    )
                )
                line_counter += 1
        else:
            split_lines = [ln.strip() for ln in block.text.splitlines() if ln.strip()]
            for _idx, text in enumerate(split_lines):
                bbox = block.bbox if len(split_lines) == 1 else None
                flattened.append(
                    OcrLine(
                        line_id=f"L{line_counter + 1:02d}",
                        text=text,
                        raw_order=line_counter,
                        reading_order=line_counter,
                        bbox=bbox,
                        confidence=block.confidence,
                        role="uncertain",
                        source_block_id=block.block_id,
                    )
                )
                line_counter += 1

    # Map block tags down to lines.
    block_tag_map = {b.block_id: b.layout_tag for b in ordered_blocks}
    classified: list[OcrLine] = []
    excluded: list[OcrLine] = []
    total = len(flattened)

    for idx, line in enumerate(flattened):
        y_norm = None
        if line.bbox is not None and page_height > 0:
            y_norm = (
                line.bbox.norm_y1 if line.bbox.norm_y1 is not None else line.bbox.y / page_height
            )
        role = _classify_role(
            line.text,
            layout_tag=block_tag_map.get(line.source_block_id or ""),
            line_index=idx,
            total_lines=total,
            y_norm=y_norm,
        )
        updated = line.model_copy(update={"role": role})
        classified.append(updated)
        if role in {"page_number", "poet_header", "dedication", "footer"}:
            excluded.append(updated)

    poetry_lines = [ln for ln in classified if ln.role == "poetry_line"]
    couplet_groups: list[list[str]] = []
    group_map: dict[str, int] = {}

    gaps = _vertical_gaps(poetry_lines)
    if len(poetry_lines) >= 2 and gaps:
        positive_gaps = [g for g in gaps if g >= -2.0]
        median_gap = statistics.median(positive_gaps) if positive_gaps else 0.0
        max_gap = max(positive_gaps) if positive_gaps else 0.0
        # Only infer couplet breaks automatically when there is a noticeable bimodal spacing jump.
        has_clear_stanza_breaks = (
            len(positive_gaps) >= 3
            and median_gap >= 0
            and max_gap > max(median_gap * 1.45, median_gap + 6.0)
        )
        if has_clear_stanza_breaks:
            threshold = max(median_gap * 1.45, median_gap + 6.0)
            current: list[str] = [poetry_lines[0].line_id]
            for idx, gap in enumerate(gaps):
                next_line = poetry_lines[idx + 1]
                if gap > threshold:
                    couplet_groups.append(current)
                    current = [next_line.line_id]
                else:
                    current.append(next_line.line_id)
            if current:
                couplet_groups.append(current)
            for gid, group in enumerate(couplet_groups):
                for lid in group:
                    group_map[lid] = gid
            if any(len(g) != 2 for g in couplet_groups):
                warnings.append(
                    OcrWarning(
                        code="irregular_couplet_grouping",
                        message=(
                            "Some inferred poetry groups do not contain exactly 2 lines; "
                            "please verify line breaks."
                        ),
                        severity="info",
                    )
                )
        else:
            warnings.append(
                OcrWarning(
                    code="couplet_breaks_ambiguous",
                    message=(
                        "Line spacing appears uniform or ambiguous; "
                        "lines were preserved without forced couplet pairing."
                    ),
                    severity="info",
                )
            )
    elif len(poetry_lines) >= 2:
        # Preserve provider-native paragraph blocks when at least two blocks exist and
        # no per-line bboxes were returned (e.g. Sarvam Document AI couplet paragraphs).
        lines_by_block: dict[str, list[str]] = {}
        block_order: list[str] = []
        for ln in poetry_lines:
            bid = ln.source_block_id or ""
            if bid not in lines_by_block:
                lines_by_block[bid] = []
                block_order.append(bid)
            lines_by_block[bid].append(ln.line_id)

        if len(block_order) >= 2 and all(len(lines_by_block[bid]) in {1, 2} for bid in block_order):
            for gid, bid in enumerate(block_order):
                group = lines_by_block[bid]
                couplet_groups.append(group)
                for lid in group:
                    group_map[lid] = gid
            if any(len(g) != 2 for g in couplet_groups):
                warnings.append(
                    OcrWarning(
                        code="irregular_couplet_grouping",
                        message=(
                            "Some provider-grouped blocks do not contain exactly 2 lines; "
                            "please verify line breaks."
                        ),
                        severity="info",
                    )
                )
            else:
                warnings.append(
                    OcrWarning(
                        code="block_grouped_couplets",
                        message=(
                            "Couplet breaks follow the OCR provider's detected paragraph blocks; "
                            "please verify against the scan."
                        ),
                        severity="info",
                    )
                )
        else:
            warnings.append(
                OcrWarning(
                    code="missing_line_geometry",
                    message=(
                        "Bounding boxes were incomplete; lines were preserved in reading order "
                        "without forced couplet pairing."
                    ),
                    severity="info",
                )
            )

    final_lines = [
        ln.model_copy(update={"couplet_group": group_map.get(ln.line_id)}) for ln in classified
    ]
    final_excluded = [
        ln
        for ln in final_lines
        if ln.role in {"page_number", "poet_header", "dedication", "footer"}
    ]

    if final_excluded:
        warnings.append(
            OcrWarning(
                code="non_poetry_elements_flagged",
                message=(
                    f"Flagged {len(final_excluded)} possible header/footer/page-number line(s); "
                    "review before transliterating."
                ),
                severity="info",
            )
        )

    reconstructed_chunks: list[str] = []
    if couplet_groups:
        line_by_id = {ln.line_id: ln for ln in final_lines}
        for group in couplet_groups:
            reconstructed_chunks.append("\n".join(line_by_id[lid].text for lid in group))
        reconstructed_text = "\n\n".join(reconstructed_chunks)
    else:
        reconstructed_text = "\n".join(
            ln.text for ln in final_lines if ln.role not in {"page_number", "dedication", "footer"}
        )

    return LayoutResult(
        blocks=ordered_blocks,
        lines=final_lines,
        excluded_lines=final_excluded,
        couplet_groups=couplet_groups,
        reconstructed_text=reconstructed_text,
        warnings=warnings,
    )
