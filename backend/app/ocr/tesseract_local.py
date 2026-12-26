"""Local offline Tesseract OCR wrapper for Urdu Nastaliq (`urd.traineddata`, M9.6)."""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from app.ocr.base import OcrError, ValidatedImage
from app.ocr.layout import reconstruct_poetry_layout
from app.ocr.preprocessing import preprocess_image
from app.ocr.schemas import (
    BoundingBox,
    OcrBlock,
    OcrDocument,
    OcrLine,
    OcrPage,
    OcrProcessingStatus,
    OcrProvider,
    OcrWarning,
    OcrWord,
    PreprocessingVariant,
)

DEFAULT_WINDOWS_TESSERACT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")


def resolve_tesseract_cmd(configured: str | None = None) -> str | None:
    """Locate the Tesseract executable without guessing non-existent paths."""
    if configured:
        candidate = Path(configured)
        if candidate.exists():
            return str(candidate)
        found = shutil.which(configured)
        if found:
            return found
        return None
    found = shutil.which("tesseract")
    if found:
        return found
    if DEFAULT_WINDOWS_TESSERACT.exists():
        return str(DEFAULT_WINDOWS_TESSERACT)
    return None


def is_tesseract_urdu_ready(
    tessdata_dir: Path, configured_cmd: str | None = None
) -> tuple[bool, bool]:
    """Return `(tesseract_available, urdu_traineddata_ready)`."""
    cmd = resolve_tesseract_cmd(configured_cmd)
    urdu_model = tessdata_dir / "urd.traineddata"
    return (cmd is not None, urdu_model.is_file() and urdu_model.stat().st_size > 100_000)


def _parse_tsv_to_blocks(
    tsv_output: str,
    *,
    image_width: int,
    image_height: int,
) -> tuple[list[OcrBlock], float | None]:
    """Parse Tesseract TSV output into structured blocks, lines, words, and mean confidence."""
    rows = tsv_output.splitlines()
    if len(rows) < 2:
        return [], None

    header = rows[0].split("\t")
    idx = {name: pos for pos, name in enumerate(header)}
    required = {
        "level",
        "block_num",
        "par_num",
        "line_num",
        "left",
        "top",
        "width",
        "height",
        "conf",
        "text",
    }
    if not required.issubset(idx):
        return [], None

    lines_map: dict[tuple[int, int, int], list[OcrWord]] = {}
    all_confs: list[float] = []

    for row in rows[1:]:
        parts = row.split("\t")
        if len(parts) < len(header):
            continue
        try:
            level = int(parts[idx["level"]])
            if level != 5:
                continue
            text = parts[idx["text"]].strip()
            if not text:
                continue
            block_num = int(parts[idx["block_num"]])
            par_num = int(parts[idx["par_num"]])
            line_num = int(parts[idx["line_num"]])
            left = float(parts[idx["left"]])
            top = float(parts[idx["top"]])
            width = max(0.0, float(parts[idx["width"]]))
            height = max(0.0, float(parts[idx["height"]]))
            raw_conf = float(parts[idx["conf"]])
        except ValueError:
            continue

        conf: float | None = None
        if raw_conf >= 0.0:
            conf = round(min(1.0, max(0.0, raw_conf / 100.0)), 4)
            all_confs.append(conf)

        norm_x1 = min(1.0, max(0.0, left / image_width)) if image_width > 0 else None
        norm_y1 = min(1.0, max(0.0, top / image_height)) if image_height > 0 else None
        norm_x2 = min(1.0, max(0.0, (left + width) / image_width)) if image_width > 0 else None
        norm_y2 = min(1.0, max(0.0, (top + height) / image_height)) if image_height > 0 else None

        word = OcrWord(
            text=text,
            bbox=BoundingBox(
                x=left,
                y=top,
                width=width,
                height=height,
                norm_x1=norm_x1,
                norm_y1=norm_y1,
                norm_x2=norm_x2,
                norm_y2=norm_y2,
            ),
            confidence=conf,
        )
        lines_map.setdefault((block_num, par_num, line_num), []).append(word)

    blocks_by_id: dict[int, list[OcrLine]] = {}
    raw_order = 0
    for (block_num, _par_num, _line_num), words in sorted(lines_map.items()):
        line_text = " ".join(w.text for w in words).strip()
        if not line_text:
            continue
        word_boxes = [w.bbox for w in words if w.bbox is not None]
        if word_boxes:
            x1 = min(b.x for b in word_boxes)
            y1 = min(b.y for b in word_boxes)
            x2 = max(b.x + b.width for b in word_boxes)
            y2 = max(b.y + b.height for b in word_boxes)
            line_bbox: BoundingBox | None = BoundingBox(
                x=x1,
                y=y1,
                width=max(0.0, x2 - x1),
                height=max(0.0, y2 - y1),
                norm_x1=min(1.0, max(0.0, x1 / image_width)) if image_width > 0 else None,
                norm_y1=min(1.0, max(0.0, y1 / image_height)) if image_height > 0 else None,
                norm_x2=min(1.0, max(0.0, x2 / image_width)) if image_width > 0 else None,
                norm_y2=min(1.0, max(0.0, y2 / image_height)) if image_height > 0 else None,
            )
        else:
            line_bbox = None

        line_confs = [w.confidence for w in words if w.confidence is not None]
        line_conf = round(sum(line_confs) / len(line_confs), 4) if line_confs else None
        blocks_by_id.setdefault(block_num, []).append(
            OcrLine(
                line_id=f"T{raw_order + 1:02d}",
                text=line_text,
                raw_order=raw_order,
                reading_order=raw_order,
                bbox=line_bbox,
                confidence=line_conf,
                words=words,
                source_block_id=f"B{block_num:02d}",
            )
        )
        raw_order += 1

    blocks: list[OcrBlock] = []
    for b_order, (block_num, blines) in enumerate(sorted(blocks_by_id.items())):
        block_boxes = [ln.bbox for ln in blines if ln.bbox is not None]
        if block_boxes:
            x1 = min(b.x for b in block_boxes)
            y1 = min(b.y for b in block_boxes)
            x2 = max(b.x + b.width for b in block_boxes)
            y2 = max(b.y + b.height for b in block_boxes)
            block_bbox: BoundingBox | None = BoundingBox(
                x=x1,
                y=y1,
                width=max(0.0, x2 - x1),
                height=max(0.0, y2 - y1),
                norm_x1=min(1.0, max(0.0, x1 / image_width)) if image_width > 0 else None,
                norm_y1=min(1.0, max(0.0, y1 / image_height)) if image_height > 0 else None,
                norm_x2=min(1.0, max(0.0, x2 / image_width)) if image_width > 0 else None,
                norm_y2=min(1.0, max(0.0, y2 / image_height)) if image_height > 0 else None,
            )
        else:
            block_bbox = None
        block_confs = [ln.confidence for ln in blines if ln.confidence is not None]
        block_conf = round(sum(block_confs) / len(block_confs), 4) if block_confs else None
        blocks.append(
            OcrBlock(
                block_id=f"B{block_num:02d}",
                text="\n".join(ln.text for ln in blines),
                raw_order=b_order,
                reading_order=b_order,
                bbox=block_bbox,
                confidence=block_conf,
                lines=blines,
            )
        )

    mean_conf = round(sum(all_confs) / len(all_confs), 4) if all_confs else None
    return blocks, mean_conf


class TesseractLocalProvider:
    """Offline Tesseract OCR provider using local `urd.traineddata`."""

    provider: OcrProvider = OcrProvider.TESSERACT_LOCAL

    def __init__(
        self,
        *,
        tessdata_dir: Path,
        tesseract_cmd: str | None = None,
        psm: int = 6,
        timeout_seconds: float = 45.0,
    ) -> None:
        self._tessdata_dir = tessdata_dir
        self._tesseract_cmd = tesseract_cmd
        self._psm = psm
        self._timeout_seconds = timeout_seconds

    def extract_page(
        self,
        image: ValidatedImage,
        *,
        variant: PreprocessingVariant = PreprocessingVariant.P2,
    ) -> OcrDocument:
        t0 = time.perf_counter()
        cmd = resolve_tesseract_cmd(self._tesseract_cmd)
        if cmd is None:
            raise OcrError(
                "Tesseract executable is not available on this server.",
                error_code="tesseract_unavailable",
                status_code=503,
            )
        urdu_data = self._tessdata_dir / "urd.traineddata"
        if not urdu_data.is_file():
            raise OcrError(
                "Urdu traineddata (urd.traineddata) is missing from local tessdata directory.",
                error_code="urdu_traineddata_missing",
                status_code=503,
            )

        proc_bytes, prep_meta = preprocess_image(
            image.data,
            variant=variant,
            original_format=image.pil_format,
        )

        suffix = ".jpg" if prep_meta.output_format == "JPEG" else ".png"
        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(proc_bytes)
                tmp_path = tmp.name

            args = [
                cmd,
                tmp_path,
                "stdout",
                "--tessdata-dir",
                str(self._tessdata_dir),
                "-l",
                "urd",
                "--psm",
                str(self._psm),
                "-c",
                "tessedit_create_tsv=1",
            ]
            completed = subprocess.run(
                args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self._timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise OcrError(
                f"Local Tesseract OCR timed out after {self._timeout_seconds:.0f}s.",
                error_code="tesseract_timeout",
                status_code=504,
            ) from exc
        except OSError as exc:
            raise OcrError(
                "Failed to execute local Tesseract binary.",
                error_code="tesseract_exec_error",
                status_code=500,
            ) from exc
        finally:
            if tmp_path and os.path.exists(tmp_path):
                with contextlib.suppress(OSError):
                    os.unlink(tmp_path)

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if completed.returncode != 0:
            raise OcrError(
                "Tesseract exited with a non-zero status while recognising this page.",
                error_code="tesseract_failed",
                status_code=500,
            )

        blocks, mean_conf = _parse_tsv_to_blocks(
            completed.stdout,
            image_width=prep_meta.output_width,
            image_height=prep_meta.output_height,
        )
        layout = reconstruct_poetry_layout(blocks, page_height=prep_meta.output_height)
        raw_text = "\n".join(b.text for b in layout.blocks if b.text.strip())
        warnings = list(layout.warnings)
        if not raw_text.strip():
            warnings.append(
                OcrWarning(
                    code="empty_ocr_output",
                    message="Tesseract returned no readable Urdu text for this image.",
                    severity="warning",
                )
            )

        page = OcrPage(
            page_index=0,
            image_width=prep_meta.output_width,
            image_height=prep_meta.output_height,
            raw_text=raw_text,
            reconstructed_text=layout.reconstructed_text,
            blocks=layout.blocks,
            lines=layout.lines,
            couplet_groups=layout.couplet_groups,
            excluded_lines=layout.excluded_lines,
            confidence=mean_conf,
            warnings=warnings,
        )

        return OcrDocument(
            provider=OcrProvider.TESSERACT_LOCAL,
            status=OcrProcessingStatus.SUCCESS if raw_text.strip() else OcrProcessingStatus.PARTIAL,
            language="urd",
            filename=image.filename,
            source_sha256=image.sha256,
            source_bytes=len(image.data),
            mime_type=image.mime_type,
            pages=[page],
            raw_text=raw_text,
            reconstructed_text=layout.reconstructed_text,
            preprocessing=prep_meta,
            processing_time_ms=elapsed_ms,
            estimated_cost_inr=0.0,
            provider_version=f"tesseract-psm{self._psm}",
            warnings=warnings,
            provenance={
                "engine": "tesseract_local",
                "language_model": "urd (tessdata_best)",
                "psm": self._psm,
            },
        )
