"""M9 single-page OCR extraction and chunked couplet-aware transliteration routes."""

from __future__ import annotations

import time
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.api.transliterate import get_lexical_store, get_optional_provider
from app.config import PROJECT_ROOT, Settings, get_settings
from app.engine.hybrid_pipeline import PipelineMode, run_hybrid_pipeline
from app.linguistics.lexical_store import LexicalStore
from app.ocr.base import OcrError, validate_image_bytes
from app.ocr.sarvam_document_ai import SarvamDocumentAiProvider
from app.ocr.schemas import OcrDocument, OcrProvider, PreprocessingVariant
from app.ocr.tesseract_local import TesseractLocalProvider
from app.providers.sarvam import SarvamClient

router = APIRouter(tags=["page"])


class PageChunkResult(BaseModel):
    """Transliteration outcome for a single couplet-aware chunk."""

    chunk_index: int
    start_line: int
    end_line: int
    original: str
    devanagari: str
    roman: str
    status: str
    execution_status: str | None = None
    warnings: list[str] = Field(default_factory=list)
    unresolved: list[str] = Field(default_factory=list)
    error: str | None = None
    latency_ms: float = 0.0
    estimated_cost_inr: float | None = None


class PageTransliterateRequest(BaseModel):
    """Request to transliterate an edited single-page Urdu poem in bounded chunks."""

    text: str = Field(min_length=1, max_length=12000)
    mode: Literal["offline", "hybrid"] = "offline"
    verified_bahr: str | None = Field(default=None, max_length=120)
    chunk_max_lines: int | None = Field(default=None, ge=1, le=20)


class PageTransliterateResponse(BaseModel):
    """Combined page transliteration with per-chunk status preservation."""

    original: str
    devanagari: str
    roman: str
    overall_status: Literal["complete", "partial", "failed"]
    mode_requested: str
    chunks: list[PageChunkResult]
    total_chunks: int
    succeeded_chunks: int
    failed_chunks: int
    total_latency_ms: float
    total_estimated_cost_inr: float | None = None
    warnings: list[str] = Field(default_factory=list)


def split_poetry_into_chunks(
    text: str,
    *,
    max_lines: int = 8,
    max_chars: int = 600,
) -> list[tuple[int, int, str]]:
    """Split Urdu page text into couplet-preserving chunks without dropping blank breaks.

    Returns list of `(start_line_0idx, end_line_0idx_inclusive, chunk_text)`.
    """
    raw_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    # Group contiguous non-empty stanzas while remembering their 0-based line spans.
    stanzas: list[tuple[int, int, str]] = []
    cur_start: int | None = None
    cur_lines: list[str] = []

    for idx, line in enumerate(raw_lines):
        if line.strip():
            if cur_start is None:
                cur_start = idx
            cur_lines.append(line)
        else:
            if cur_lines and cur_start is not None:
                stanzas.append((cur_start, idx - 1, "\n".join(cur_lines)))
                cur_start = None
                cur_lines = []
    if cur_lines and cur_start is not None:
        stanzas.append((cur_start, len(raw_lines) - 1, "\n".join(cur_lines)))

    if not stanzas:
        return []

    chunks: list[tuple[int, int, str]] = []
    buf_start: int | None = None
    buf_end: int = 0
    buf_parts: list[str] = []
    buf_lines = 0
    buf_chars = 0

    def _flush() -> None:
        nonlocal buf_start, buf_end, buf_parts, buf_lines, buf_chars
        if buf_parts and buf_start is not None:
            chunks.append((buf_start, buf_end, "\n\n".join(buf_parts)))
        buf_start = None
        buf_end = 0
        buf_parts = []
        buf_lines = 0
        buf_chars = 0

    for s_start, s_end, s_text in stanzas:
        s_lines_list = s_text.split("\n")
        s_line_count = len(s_lines_list)
        s_char_count = len(s_text)

        # If a single stanza exceeds limits (e.g., no blank lines), split by pairs/max_lines.
        if s_line_count > max_lines or s_char_count > max_chars:
            _flush()
            step = max(2, min(max_lines, 6)) if max_lines >= 2 else 1
            sub_idx = 0
            while sub_idx < s_line_count:
                take = step
                # Try not to exceed max_chars unless single line is huge.
                while (
                    take > 1 and len("\n".join(s_lines_list[sub_idx : sub_idx + take])) > max_chars
                ):
                    take -= 1
                piece_lines = s_lines_list[sub_idx : sub_idx + take]
                chunks.append(
                    (
                        s_start + sub_idx,
                        s_start + sub_idx + len(piece_lines) - 1,
                        "\n".join(piece_lines),
                    )
                )
                sub_idx += take
            continue

        projected_lines = buf_lines + s_line_count + (1 if buf_parts else 0)
        projected_chars = buf_chars + s_char_count + (2 if buf_parts else 0)
        if buf_parts and (projected_lines > max_lines or projected_chars > max_chars):
            _flush()

        if buf_start is None:
            buf_start = s_start
        buf_end = s_end
        buf_parts.append(s_text)
        buf_lines = (buf_lines + 1 if buf_lines else 0) + s_line_count
        buf_chars = (buf_chars + 2 if buf_chars else 0) + s_char_count

    _flush()
    return chunks


@router.post("/ocr/extract", response_model=OcrDocument)
async def ocr_extract_endpoint(
    file: UploadFile = File(...),
    provider: Literal["tesseract_local", "sarvam_doc_ai"] = Form("tesseract_local"),
    preprocessing: Literal["P0", "P1", "P2", "P3", "P4", "P5"] = Form("P2"),
    psm: int = Form(6),
    settings: Settings = Depends(get_settings),
) -> OcrDocument:
    """Extract Urdu text from a single uploaded PNG/JPEG page image."""
    if psm not in {3, 4, 6, 11, 12}:
        raise HTTPException(status_code=422, detail="Unsupported Tesseract PSM value.")

    raw_bytes = await file.read(settings.ocr_max_file_bytes + 1)
    try:
        validated = validate_image_bytes(
            raw_bytes,
            filename=file.filename,
            max_file_bytes=settings.ocr_max_file_bytes,
            max_dimension=settings.ocr_max_dimension,
        )
    except OcrError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    variant = PreprocessingVariant(preprocessing)
    selected_provider = OcrProvider(provider)

    if selected_provider is OcrProvider.SARVAM_DOC_AI:
        if not settings.allow_document_ocr or not settings.has_sarvam_api_key:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Sarvam Document AI OCR is disabled or unconfigured on this server "
                    "(ALLOW_DOCUMENT_OCR=false)."
                ),
            )
        ocr_impl = SarvamDocumentAiProvider(settings)
    else:
        ocr_impl = TesseractLocalProvider(
            tessdata_dir=PROJECT_ROOT / settings.tessdata_dir,
            tesseract_cmd=settings.tesseract_cmd,
            psm=psm,
        )

    try:
        return ocr_impl.extract_page(validated, variant=variant)
    except OcrError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/page/transliterate", response_model=PageTransliterateResponse)
async def page_transliterate_endpoint(
    payload: PageTransliterateRequest,
    settings: Settings = Depends(get_settings),
    store: LexicalStore = Depends(get_lexical_store),
    provider: SarvamClient | None = Depends(get_optional_provider),
) -> PageTransliterateResponse:
    """Transliterate an edited Urdu poetry page sequentially in bounded couplet-aware chunks."""
    if not payload.text.strip():
        raise HTTPException(status_code=422, detail="Page text must not be empty.")

    requested_mode = PipelineMode(payload.mode)
    if requested_mode is PipelineMode.HYBRID and (
        not settings.allow_live_inference or provider is None
    ):
        raise HTTPException(
            status_code=503,
            detail="Live inference is disabled or unconfigured on this server. Use mode='offline'.",
        )

    max_lines = payload.chunk_max_lines or settings.page_chunk_max_lines
    chunks_spec = split_poetry_into_chunks(
        payload.text,
        max_lines=min(max_lines, settings.max_transliterate_lines),
        max_chars=min(settings.page_chunk_max_chars, settings.max_transliterate_chars),
    )
    if not chunks_spec:
        raise HTTPException(status_code=422, detail="No non-empty poetry lines found.")
    if len(chunks_spec) > 24:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Single-page input split into {len(chunks_spec)} chunks, "
                "exceeding the limit of 24 chunks."
            ),
        )

    chunk_results: list[PageChunkResult] = []
    warnings: list[str] = []
    t_all = time.perf_counter()
    total_cost: float = 0.0
    any_cost = False
    succeeded = 0
    failed = 0

    for idx, (s_line, e_line, chunk_text) in enumerate(chunks_spec):
        if (
            idx > 0
            and requested_mode is PipelineMode.HYBRID
            and settings.page_chunk_pacing_seconds > 0
        ):
            time.sleep(settings.page_chunk_pacing_seconds)

        t0 = time.perf_counter()
        try:
            res = run_hybrid_pipeline(
                chunk_text,
                mode=requested_mode,
                store=store,
                provider=provider,
                model_id=settings.hybrid_default_model,
                enable_fallback_fix=True,
                include_lexical_meta=True,
                include_grammar_constraints=True,
                enable_mwe_evidence=True,
                enable_morph_hints=True,
                enable_persian_plural=True,
                enable_joint_phrase=settings.enable_contrastive_boundary,
                enable_contrastive_boundary=settings.enable_contrastive_boundary,
                contrastive_model_id=settings.hybrid_default_model,
                max_contrastive_calls=settings.max_contrastive_calls,
                include_diagnostics=False,
                verified_bahr=payload.verified_bahr,
                experiment_id="api_page_transliterate",
            )
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            raw_cost = res.metadata.get("estimated_cost_inr")
            chunk_cost: float | None = (
                float(raw_cost) if isinstance(raw_cost, (int, float)) else None
            )
            if chunk_cost is not None:
                total_cost += chunk_cost
                any_cost = True
            exec_status = str(res.metadata.get("execution_status") or res.status)
            chunk_results.append(
                PageChunkResult(
                    chunk_index=idx,
                    start_line=s_line,
                    end_line=e_line,
                    original=res.original,
                    devanagari=res.devanagari,
                    roman=res.roman,
                    status=res.status,
                    execution_status=exec_status,
                    warnings=list(res.warnings),
                    unresolved=list(res.unresolved),
                    latency_ms=elapsed,
                    estimated_cost_inr=chunk_cost,
                )
            )
            succeeded += 1
        except Exception:
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            failed += 1
            msg = f"Chunk {idx + 1} (lines {s_line + 1}–{e_line + 1}) failed to transliterate."
            warnings.append(msg)
            chunk_results.append(
                PageChunkResult(
                    chunk_index=idx,
                    start_line=s_line,
                    end_line=e_line,
                    original=chunk_text,
                    devanagari="",
                    roman="",
                    status="failed",
                    execution_status="failed",
                    warnings=[],
                    unresolved=[],
                    error=msg,
                    latency_ms=elapsed,
                )
            )

    total_latency = round((time.perf_counter() - t_all) * 1000.0, 2)
    if failed == 0:
        overall: Literal["complete", "partial", "failed"] = "complete"
    elif succeeded > 0:
        overall = "partial"
    else:
        overall = "failed"

    return PageTransliterateResponse(
        original="\n\n".join(c.original for c in chunk_results),
        devanagari="\n\n".join(c.devanagari for c in chunk_results if c.devanagari),
        roman="\n\n".join(c.roman for c in chunk_results if c.roman),
        overall_status=overall,
        mode_requested=payload.mode,
        chunks=chunk_results,
        total_chunks=len(chunk_results),
        succeeded_chunks=succeeded,
        failed_chunks=failed,
        total_latency_ms=total_latency,
        total_estimated_cost_inr=round(total_cost, 6) if any_cost else None,
        warnings=warnings,
    )
