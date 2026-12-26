"""Sarvam Document AI Parse wrapper for Urdu Nastaliq OCR (M9.5).

Uses `client.doc_ai.parse(..., language="ur-IN", output_format="json")` with explicit
`allow_document_ocr` guard, bounded polling, sanitised error handling, and transparent
per-page cost accounting (₹0.50/page ex-GST introductory pricing).
"""

from __future__ import annotations

import time
from typing import Any

from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError

from app.config import Settings
from app.ocr.base import OcrError, ValidatedImage
from app.ocr.layout import reconstruct_poetry_layout
from app.ocr.preprocessing import preprocess_image
from app.ocr.schemas import (
    BoundingBox,
    OcrBlock,
    OcrDocument,
    OcrPage,
    OcrProcessingStatus,
    OcrProvider,
    OcrWarning,
    PreprocessingVariant,
)

TERMINAL_SUCCESS = {"completed", "succeeded", "success", "done", "partial"}
TERMINAL_FAILURE = {"failed", "error", "cancelled", "canceled"}


def _safe_bbox(block: Any, *, page_width: int, page_height: int) -> BoundingBox | None:
    bbox_norm = getattr(block, "bbox_norm", None)
    coords = getattr(block, "coordinates", None)

    norm_x1 = norm_y1 = norm_x2 = norm_y2 = None
    if isinstance(bbox_norm, (list, tuple)) and len(bbox_norm) == 4:
        try:
            nx1, ny1, nx2, ny2 = (float(v) for v in bbox_norm)
            norm_x1 = min(1.0, max(0.0, nx1))
            norm_y1 = min(1.0, max(0.0, ny1))
            norm_x2 = min(1.0, max(0.0, nx2))
            norm_y2 = min(1.0, max(0.0, ny2))
        except (TypeError, ValueError):
            pass

    px_x = px_y = px_w = px_h = None
    if coords is not None:
        # Handle both dict and pydantic coordinate shapes cleanly.
        get = (
            (lambda k: coords.get(k))
            if isinstance(coords, dict)
            else (lambda k: getattr(coords, k, None))
        )
        x1 = get("x1")
        y1 = get("y1")
        x2 = get("x2")
        y2 = get("y2")
        if all(isinstance(v, (int, float)) for v in (x1, y1, x2, y2)):
            px_x, px_y = float(x1), float(y1)
            px_w = max(0.0, float(x2) - float(x1))
            px_h = max(0.0, float(y2) - float(y1))
        else:
            cx, cy, cw, ch = get("x"), get("y"), get("width"), get("height")
            if all(isinstance(v, (int, float)) for v in (cx, cy, cw, ch)):
                px_x, px_y, px_w, px_h = (
                    float(cx),
                    float(cy),
                    max(0.0, float(cw)),
                    max(0.0, float(ch)),
                )

    if (
        px_x is None
        and norm_x1 is not None
        and norm_y1 is not None
        and norm_x2 is not None
        and norm_y2 is not None
    ):
        px_x = norm_x1 * page_width
        px_y = norm_y1 * page_height
        px_w = max(0.0, (norm_x2 - norm_x1) * page_width)
        px_h = max(0.0, (norm_y2 - norm_y1) * page_height)

    if px_x is None or px_y is None or px_w is None or px_h is None:
        return None

    return BoundingBox(
        x=px_x,
        y=px_y,
        width=px_w,
        height=px_h,
        norm_x1=norm_x1,
        norm_y1=norm_y1,
        norm_x2=norm_x2,
        norm_y2=norm_y2,
    )


def _extract_pages_from_results(
    results: Any, *, fallback_width: int, fallback_height: int
) -> tuple[list[OcrPage], list[OcrWarning], int]:
    warnings: list[OcrWarning] = []
    pages: list[OcrPage] = []

    documents = getattr(results, "documents", None) or []
    usage = getattr(results, "usage", None)
    billed_pages = 0
    if usage is not None:
        for attr in ("pages_succeeded", "pages_processed", "pages_total"):
            val = getattr(usage, attr, None)
            if isinstance(val, int) and val > 0:
                billed_pages = val
                break

    page_counter = 0
    for doc_item in documents:
        doc_warnings = getattr(doc_item, "warnings", None) or []
        for w in doc_warnings:
            warnings.append(
                OcrWarning(code="provider_warning", message=str(w)[:240], severity="warning")
            )
        doc_pages = getattr(doc_item, "pages", None) or []
        for p in doc_pages:
            p_width = int(getattr(p, "image_width", None) or fallback_width)
            p_height = int(getattr(p, "image_height", None) or fallback_height)
            raw_blocks = getattr(p, "blocks", None) or []
            parsed_blocks: list[OcrBlock] = []
            for idx, b in enumerate(raw_blocks):
                text = str(getattr(b, "text", None) or "").strip()
                if not text:
                    continue
                block_id = str(getattr(b, "block_id", None) or f"D{idx + 1:02d}")
                reading_order = getattr(b, "reading_order", None)
                order_val = (
                    int(reading_order)
                    if isinstance(reading_order, int) and reading_order >= 0
                    else idx
                )
                layout_tag = getattr(b, "layout_tag", None)
                bbox = _safe_bbox(b, page_width=p_width, page_height=p_height)
                parsed_blocks.append(
                    OcrBlock(
                        block_id=block_id,
                        text=text,
                        raw_order=idx,
                        reading_order=order_val,
                        layout_tag=str(layout_tag) if layout_tag else None,
                        bbox=bbox,
                        # Doc AI Parse does not expose per-block confidence; never fabricate.
                        confidence=None,
                    )
                )

            layout = reconstruct_poetry_layout(parsed_blocks, page_height=p_height)
            raw_text = "\n".join(b.text for b in layout.blocks if b.text.strip())
            page_warnings = list(layout.warnings)
            if not raw_text.strip():
                page_warnings.append(
                    OcrWarning(
                        code="empty_ocr_output",
                        message="Sarvam Document AI returned no text blocks for this page.",
                        severity="warning",
                    )
                )
            pages.append(
                OcrPage(
                    page_index=page_counter,
                    image_width=p_width,
                    image_height=p_height,
                    raw_text=raw_text,
                    reconstructed_text=layout.reconstructed_text,
                    blocks=layout.blocks,
                    lines=layout.lines,
                    couplet_groups=layout.couplet_groups,
                    excluded_lines=layout.excluded_lines,
                    confidence=None,
                    warnings=page_warnings,
                )
            )
            page_counter += 1

    if billed_pages == 0 and pages:
        billed_pages = len(pages)
    return pages, warnings, billed_pages


class SarvamDocumentAiProvider:
    """Server-side wrapper around Sarvam Document AI Parse API (`ur-IN`, JSON output)."""

    provider: OcrProvider = OcrProvider.SARVAM_DOC_AI

    def __init__(
        self,
        settings: Settings,
        *,
        sdk_client: Any | None = None,
        poll_interval_seconds: float = 1.5,
        max_poll_attempts: int = 40,
    ) -> None:
        self._settings = settings
        self._sdk_client = sdk_client
        self._poll_interval_seconds = poll_interval_seconds
        self._max_poll_attempts = max_poll_attempts

    def _get_client(self) -> Any:
        if self._sdk_client is not None:
            return self._sdk_client
        api_key = self._settings.get_sarvam_api_key_value()
        self._sdk_client = SarvamAI(
            api_subscription_key=api_key,
            timeout=self._settings.sarvam_timeout_seconds,
        )
        return self._sdk_client

    def extract_page(
        self,
        image: ValidatedImage,
        *,
        variant: PreprocessingVariant = PreprocessingVariant.P0,
    ) -> OcrDocument:
        if not self._settings.allow_document_ocr:
            raise OcrError(
                "Sarvam Document AI OCR is disabled on this server (ALLOW_DOCUMENT_OCR=false).",
                error_code="doc_ai_disabled",
                status_code=503,
            )
        if self._sdk_client is None and not self._settings.has_sarvam_api_key:
            raise OcrError(
                "SARVAM_API_KEY is not configured on this server.",
                error_code="missing_api_key",
                status_code=503,
            )

        t0 = time.perf_counter()
        proc_bytes, prep_meta = preprocess_image(
            image.data,
            variant=variant,
            original_format=image.pil_format,
        )
        send_mime = "image/jpeg" if prep_meta.output_format == "JPEG" else "image/png"
        send_name = image.filename
        if prep_meta.output_format == "PNG" and not send_name.lower().endswith(".png"):
            send_name = f"{send_name}.png"

        client = self._get_client()
        try:
            start_resp = client.doc_ai.parse(
                file=[(send_name, proc_bytes, send_mime)],
                language="ur-IN",
                output_format="json",
                content_type="printed",
                auto_orient=True,
            )
        except ApiError as exc:
            status_code = getattr(exc, "status_code", None)
            if status_code == 429:
                raise OcrError(
                    "Sarvam Document AI rate limit reached (HTTP 429). Please wait and retry.",
                    error_code="rate_limited",
                    status_code=429,
                ) from exc
            raise OcrError(
                f"Sarvam Document AI failed to start OCR job (HTTP {status_code or 'error'}).",
                error_code="doc_ai_submit_failed",
                status_code=502,
            ) from exc
        except Exception as exc:
            raise OcrError(
                "Unable to reach Sarvam Document AI service.",
                error_code="doc_ai_network_error",
                status_code=502,
            ) from exc

        job_id = str(getattr(start_resp, "job_id", "") or "")
        if not job_id:
            raise OcrError(
                "Sarvam Document AI did not return a job identifier.",
                error_code="doc_ai_missing_job_id",
                status_code=502,
            )

        job_status = str(getattr(start_resp, "status", "") or "").lower()
        for _attempt in range(self._max_poll_attempts):
            if job_status in TERMINAL_SUCCESS or job_status in TERMINAL_FAILURE:
                break
            if self._poll_interval_seconds > 0:
                time.sleep(self._poll_interval_seconds)
            try:
                status_resp = client.doc_ai.get_status(job_id)
                job_status = str(getattr(status_resp, "status", "") or "").lower()
            except ApiError as exc:
                status_code = getattr(exc, "status_code", None)
                if status_code == 429:
                    raise OcrError(
                        "Sarvam Document AI rate-limited status polling (HTTP 429).",
                        error_code="rate_limited",
                        status_code=429,
                    ) from exc
                raise OcrError(
                    f"Sarvam Document AI status check failed (HTTP {status_code or 'error'}).",
                    error_code="doc_ai_status_failed",
                    status_code=502,
                ) from exc
            except Exception as exc:
                raise OcrError(
                    "Connection error while polling Sarvam Document AI job.",
                    error_code="doc_ai_poll_error",
                    status_code=502,
                ) from exc

        if job_status in TERMINAL_FAILURE:
            raise OcrError(
                f"Sarvam Document AI job ended with status '{job_status}'.",
                error_code="doc_ai_job_failed",
                status_code=502,
            )
        if job_status not in TERMINAL_SUCCESS:
            raise OcrError(
                f"Sarvam Document AI job timed out after {self._max_poll_attempts} polls.",
                error_code="doc_ai_timeout",
                status_code=504,
            )

        try:
            results = client.doc_ai.get_results(job_id, format="json")
        except ApiError as exc:
            status_code = getattr(exc, "status_code", None)
            raise OcrError(
                f"Sarvam Document AI failed to retrieve results (HTTP {status_code or 'error'}).",
                error_code="doc_ai_results_failed",
                status_code=502,
            ) from exc
        except Exception as exc:
            raise OcrError(
                "Connection error while retrieving Sarvam Document AI results.",
                error_code="doc_ai_results_error",
                status_code=502,
            ) from exc

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        pages, doc_warnings, billed_pages = _extract_pages_from_results(
            results,
            fallback_width=prep_meta.output_width,
            fallback_height=prep_meta.output_height,
        )
        all_warnings = list(doc_warnings)
        for p in pages:
            all_warnings.extend(p.warnings)

        raw_text = "\n\n".join(p.raw_text for p in pages if p.raw_text.strip())
        reconstructed_text = "\n\n".join(
            p.reconstructed_text for p in pages if p.reconstructed_text.strip()
        )
        est_cost = round(billed_pages * self._settings.ocr_cost_per_page_inr, 6)

        status = OcrProcessingStatus.SUCCESS
        if not raw_text.strip() or job_status == "partial":
            status = OcrProcessingStatus.PARTIAL

        return OcrDocument(
            provider=OcrProvider.SARVAM_DOC_AI,
            status=status,
            language="ur-IN",
            filename=image.filename,
            source_sha256=image.sha256,
            source_bytes=len(image.data),
            mime_type=image.mime_type,
            pages=pages,
            raw_text=raw_text,
            reconstructed_text=reconstructed_text,
            preprocessing=prep_meta,
            processing_time_ms=elapsed_ms,
            estimated_cost_inr=est_cost,
            provider_job_id=job_id,
            provider_version="doc-ai-parse-v1",
            warnings=all_warnings,
            provenance={
                "engine": "sarvam_doc_ai",
                "endpoint": "POST /doc-ai/v1/job/parse",
                "language": "ur-IN",
                "output_format": "json",
                "content_type": "printed",
                "billed_pages": billed_pages,
            },
        )
