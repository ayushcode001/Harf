"""M9 single-page OCR extraction and chunked couplet-aware transliteration routes."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.api.transliterate import get_a3_cache, get_lexical_store, get_optional_provider
from app.config import PROJECT_ROOT, Settings, get_settings
from app.engine.a3_cache import A3ResultCache
from app.engine.a3_production import BatchStrategy, run_a3_document
from app.engine.hybrid_pipeline import PipelineMode, run_hybrid_pipeline
from app.engine.poetry_orchestrator import orchestrate_poetry_document, split_poetry_into_chunks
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
    cache: A3ResultCache = Depends(get_a3_cache),
) -> PageTransliterateResponse:
    """Transliterate an edited Urdu poetry page sequentially or via Model-First A3."""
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

    if (
        requested_mode is PipelineMode.HYBRID
        and settings.hybrid_strategy == "model_first_a3"
        and provider is not None
    ):
        a3_doc = await run_a3_document(
            payload.text,
            provider=provider,
            model_id=settings.hybrid_default_model,
            batch_strategy=BatchStrategy(settings.a3_batch_strategy),
            batch_shers=settings.a3_batch_shers,
            max_concurrency=settings.a3_max_concurrency,
            cache=cache,
            use_cache=settings.a3_cache_enabled,
            experiment_id="api_page_a3",
        )
        chunk_rows = [
            PageChunkResult(
                chunk_index=u.unit_index,
                start_line=u.line_indices[0] if u.line_indices else 0,
                end_line=u.line_indices[-1] if u.line_indices else 0,
                original="\n".join(u.urdu_lines),
                devanagari="\n".join(u.deva_lines),
                roman="\n".join(u.roman_lines),
                status=u.status,
                execution_status=(
                    "hybrid_ok"
                    if u.status == "complete"
                    else ("hybrid_degraded" if u.status == "partial" else "hybrid_failed")
                ),
                warnings=u.warnings,
                unresolved=[],
                error=u.error,
                latency_ms=u.latency_ms,
                estimated_cost_inr=u.estimated_cost_inr,
            )
            for u in a3_doc.units
        ]
        succ = sum(1 for u in a3_doc.units if u.status != "failed")
        fail = len(a3_doc.units) - succ
        return PageTransliterateResponse(
            original=a3_doc.original,
            devanagari=a3_doc.devanagari,
            roman=a3_doc.roman,
            overall_status=a3_doc.status,  # type: ignore[arg-type]
            mode_requested=payload.mode,
            chunks=chunk_rows,
            total_chunks=len(chunk_rows),
            succeeded_chunks=succ,
            failed_chunks=fail,
            total_latency_ms=a3_doc.timings.total_ms,
            total_estimated_cost_inr=a3_doc.estimated_cost_inr,
            warnings=a3_doc.warnings,
        )

    max_lines = payload.chunk_max_lines or settings.page_chunk_max_lines
    effective_max_lines = min(max_lines, settings.max_transliterate_lines)
    effective_max_chars = min(settings.page_chunk_max_chars, settings.max_transliterate_chars)
    chunks_spec = split_poetry_into_chunks(
        payload.text,
        max_lines=effective_max_lines,
        max_chars=effective_max_chars,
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

    doc = orchestrate_poetry_document(
        payload.text,
        mode=requested_mode,
        store=store,
        provider=provider,
        model_id=settings.hybrid_default_model,
        chunk_max_lines=effective_max_lines,
        chunk_max_chars=effective_max_chars,
        pacing_seconds=settings.page_chunk_pacing_seconds,
        enable_morph=settings.enable_morph_candidates,
        dedupe_canonical_roman=settings.dedupe_canonical_roman,
        enable_contrastive_boundary=settings.enable_contrastive_boundary,
        max_contrastive_per_chunk=min(6, settings.max_contrastive_calls),
        max_contrastive_document=settings.max_document_contrastive_calls,
        include_diagnostics=False,
        verified_bahr=payload.verified_bahr,
        experiment_id="api_page_transliterate",
        pipeline_fn=run_hybrid_pipeline,
    )
    return PageTransliterateResponse(
        original=doc.original,
        devanagari=doc.devanagari,
        roman=doc.roman,
        overall_status=doc.overall_status,
        mode_requested=payload.mode,
        chunks=[
            PageChunkResult(
                chunk_index=c.chunk_index,
                start_line=c.start_line,
                end_line=c.end_line,
                original=c.original,
                devanagari=c.devanagari,
                roman=c.roman,
                status=c.status,
                execution_status=c.execution_status,
                warnings=c.warnings,
                unresolved=c.unresolved,
                error=c.error,
                latency_ms=c.latency_ms,
                estimated_cost_inr=c.estimated_cost_inr,
            )
            for c in doc.chunks
        ],
        total_chunks=doc.total_chunks,
        succeeded_chunks=doc.succeeded_chunks,
        failed_chunks=doc.failed_chunks,
        total_latency_ms=doc.total_latency_ms,
        total_estimated_cost_inr=doc.total_estimated_cost_inr,
        warnings=doc.warnings,
    )
