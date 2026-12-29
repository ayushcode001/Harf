"""Production-facing `POST /api/transliterate` and SSE `/api/transliterate/stream` routes.

Supports instant rollback between `legacy_hybrid` (frozen A0) and `model_first_a3`
via `Settings.hybrid_strategy`, preserving backward-compatible API contracts and
reusing a singleton SarvamClient HTTP connection pool.
"""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.config import PROJECT_ROOT, Settings, get_settings
from app.engine.a3_cache import A3ResultCache
from app.engine.a3_production import BatchStrategy, iter_a3_stream_events, run_a3_document
from app.engine.hybrid_pipeline import PipelineMode
from app.engine.poetry_orchestrator import orchestrate_poetry_document
from app.linguistics.lexical_store import LexicalStore
from app.providers.sarvam import SarvamClient

router = APIRouter(tags=["transliteration"])


class TransliterateRequest(BaseModel):
    """Strict input contract — browser cannot override credentials, URLs, or model limits."""

    text: str = Field(min_length=1, max_length=2000)
    mode: Literal["offline", "hybrid", "hybrid_prism", "diagnostic"] = "offline"
    verified_bahr: str | None = Field(default=None, max_length=120)
    include_diagnostics: bool = False
    bypass_cache: bool = False


class TransliterateResponse(BaseModel):
    """Public response payload returned by `/api/transliterate`."""

    original: str
    devanagari: str
    roman: str
    status: str
    warnings: list[str]
    unresolved: list[str]
    metadata: dict[str, object]
    diagnostics: dict[str, object] | None = None


@lru_cache(maxsize=1)
def _get_default_store() -> LexicalStore:
    settings = get_settings()
    db_path = PROJECT_ROOT / settings.lexicon_db_path
    seed_path = PROJECT_ROOT / settings.seed_lexicon_path
    store = LexicalStore(db_path if db_path.exists() else ":memory:")
    if store.count_entries("L1") == 0 and seed_path.exists():
        store.load_seed_json(seed_path)
    return store


@lru_cache(maxsize=1)
def _get_a3_cache() -> A3ResultCache:
    settings = get_settings()
    return A3ResultCache(
        max_entries=settings.a3_cache_max_entries,
        ttl_seconds=settings.a3_cache_ttl_seconds,
    )


@lru_cache(maxsize=1)
def _get_cached_provider(api_key_value: str, base_url: str, timeout_s: float) -> SarvamClient:
    """Reuse one SarvamClient instance so underlying HTTP connections stay pooled."""
    settings = get_settings()
    del api_key_value, base_url, timeout_s
    return SarvamClient(settings)


def get_lexical_store() -> LexicalStore:
    return _get_default_store()


def get_a3_cache() -> A3ResultCache:
    return _get_a3_cache()


def get_optional_provider(settings: Settings = Depends(get_settings)) -> SarvamClient | None:
    if not settings.allow_live_inference or not settings.has_sarvam_api_key:
        return None
    return _get_cached_provider(
        settings.get_sarvam_api_key_value(),
        settings.sarvam_api_base_url,
        settings.sarvam_timeout_seconds,
    )


def _validate_text_limits(raw: str, settings: Settings) -> None:
    if not raw.strip():
        raise HTTPException(status_code=422, detail="Input text must not be empty or whitespace.")
    if len(raw) > settings.max_transliterate_chars:
        raise HTTPException(
            status_code=422,
            detail=f"Input exceeds maximum length of {settings.max_transliterate_chars} chars.",
        )
    if len(raw.split("\n")) > settings.max_transliterate_lines:
        raise HTTPException(
            status_code=422,
            detail=f"Input exceeds maximum of {settings.max_transliterate_lines} lines.",
        )


def _a3_doc_to_response(doc: object) -> TransliterateResponse:
    from app.engine.a3_production import A3DocumentResult

    assert isinstance(doc, A3DocumentResult)
    return TransliterateResponse(
        original=doc.original,
        devanagari=doc.devanagari,
        roman=doc.roman,
        status=doc.status,
        warnings=doc.warnings,
        unresolved=[],
        metadata={
            "method": "model_first_a3",
            "execution_status": doc.execution_status,
            "hybrid_strategy": doc.strategy,
            "batch_strategy": doc.batch_strategy,
            "model_id": doc.model_id,
            "prompt_version": doc.prompt_version,
            "latency_ms": doc.timings.total_ms,
            "timings": doc.timings.model_dump(),
            "cache_hit": doc.cache_hits > 0 and doc.api_calls == 0,
            "cache_hits": doc.cache_hits,
            "api_calls": doc.api_calls,
            "input_tokens": doc.input_tokens,
            "output_tokens": doc.output_tokens,
            "reasoning_tokens": doc.reasoning_tokens,
            "estimated_cost_inr": doc.estimated_cost_inr,
            "compact_status": "a3_ok" if doc.status == "complete" else doc.status,
            "annotations_available": False,
        },
        diagnostics=None,  # Truthful: do not fabricate token-level annotations for A3.
    )


@router.post("/transliterate", response_model=TransliterateResponse)
async def transliterate_endpoint(
    payload: TransliterateRequest,
    settings: Settings = Depends(get_settings),
    store: LexicalStore = Depends(get_lexical_store),
    provider: SarvamClient | None = Depends(get_optional_provider),
    cache: A3ResultCache = Depends(get_a3_cache),
) -> TransliterateResponse:
    """Transliterate Urdu poetry via Offline, legacy A0 hybrid, or Model-First A3."""
    t_parse = time.perf_counter()
    raw = payload.text
    _validate_text_limits(raw, settings)
    requested_mode = PipelineMode(payload.mode)
    if requested_mode in {PipelineMode.HYBRID, PipelineMode.HYBRID_PRISM} and (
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
            raw,
            provider=provider,
            model_id=settings.hybrid_default_model,
            batch_strategy=BatchStrategy(settings.a3_batch_strategy),
            batch_shers=settings.a3_batch_shers,
            max_concurrency=settings.a3_max_concurrency,
            cache=cache,
            use_cache=bool(settings.a3_cache_enabled and not payload.bypass_cache),
            experiment_id="api_a3",
        )
        a3_doc.timings.parse_ms = round((time.perf_counter() - t_parse) * 1000.0, 2)
        return _a3_doc_to_response(a3_doc)

    doc = orchestrate_poetry_document(
        raw,
        mode=requested_mode,
        store=store,
        provider=provider,
        model_id=settings.hybrid_default_model,
        chunk_max_lines=min(settings.page_chunk_max_lines, settings.max_transliterate_lines),
        chunk_max_chars=min(settings.page_chunk_max_chars, settings.max_transliterate_chars),
        pacing_seconds=0.0,
        enable_morph=settings.enable_morph_candidates,
        dedupe_canonical_roman=settings.dedupe_canonical_roman,
        enable_contrastive_boundary=settings.enable_contrastive_boundary,
        max_contrastive_per_chunk=min(6, settings.max_contrastive_calls),
        max_contrastive_document=settings.max_document_contrastive_calls,
        include_diagnostics=payload.include_diagnostics,
        verified_bahr=payload.verified_bahr,
        experiment_id="api_transliterate",
    )
    meta = dict(doc.metadata)
    meta.setdefault("hybrid_strategy", "legacy_hybrid")
    meta.setdefault("annotations_available", bool(doc.diagnostics))
    return TransliterateResponse(
        original=doc.original,
        devanagari=doc.devanagari,
        roman=doc.roman,
        status=doc.overall_status,
        warnings=doc.warnings,
        unresolved=doc.unresolved,
        metadata=meta,
        diagnostics=doc.diagnostics,
    )


def _sse_frame(event_name: str, data: dict[str, object]) -> str:
    return f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/transliterate/stream")
async def transliterate_stream_endpoint(
    payload: TransliterateRequest,
    settings: Settings = Depends(get_settings),
    store: LexicalStore = Depends(get_lexical_store),
    provider: SarvamClient | None = Depends(get_optional_provider),
    cache: A3ResultCache = Depends(get_a3_cache),
) -> StreamingResponse:
    """Progressive SSE stream delivering validated shers in order as batches finish."""
    raw = payload.text
    _validate_text_limits(raw, settings)
    requested_mode = PipelineMode(payload.mode)
    if requested_mode in {PipelineMode.HYBRID, PipelineMode.HYBRID_PRISM} and (
        not settings.allow_live_inference or provider is None
    ):
        raise HTTPException(
            status_code=503,
            detail="Live inference is disabled or unconfigured on this server. Use mode='offline'.",
        )

    async def _gen() -> AsyncIterator[str]:
        if (
            requested_mode is PipelineMode.HYBRID
            and settings.hybrid_strategy == "model_first_a3"
            and provider is not None
        ):
            async for ev in iter_a3_stream_events(
                raw,
                provider=provider,
                model_id=settings.hybrid_default_model,
                batch_strategy=BatchStrategy(settings.a3_batch_strategy),
                batch_shers=max(1, settings.a3_batch_shers),
                max_concurrency=settings.a3_max_concurrency,
                cache=cache,
                use_cache=bool(settings.a3_cache_enabled and not payload.bypass_cache),
                experiment_id="api_a3_stream",
            ):
                ev_type = str(ev.get("event") or "progress")
                yield _sse_frame(ev_type, ev)
            return

        # Non-A3 paths (offline / legacy_hybrid): emit truthful single-step progress + complete.
        yield _sse_frame(
            "progress",
            {
                "event": "progress",
                "message": "Processing couplets…"
                if requested_mode is PipelineMode.OFFLINE
                else "Checking readings…",
                "completed_units": 0,
                "total_units": 1,
            },
        )
        doc = orchestrate_poetry_document(
            raw,
            mode=requested_mode,
            store=store,
            provider=provider,
            model_id=settings.hybrid_default_model,
            chunk_max_lines=min(settings.page_chunk_max_lines, settings.max_transliterate_lines),
            chunk_max_chars=min(settings.page_chunk_max_chars, settings.max_transliterate_chars),
            pacing_seconds=0.0,
            enable_morph=settings.enable_morph_candidates,
            dedupe_canonical_roman=settings.dedupe_canonical_roman,
            enable_contrastive_boundary=settings.enable_contrastive_boundary,
            max_contrastive_per_chunk=min(6, settings.max_contrastive_calls),
            max_contrastive_document=settings.max_document_contrastive_calls,
            include_diagnostics=payload.include_diagnostics,
            verified_bahr=payload.verified_bahr,
            experiment_id="api_stream_legacy",
        )
        meta = dict(doc.metadata)
        meta.setdefault("hybrid_strategy", "legacy_hybrid")
        meta.setdefault("annotations_available", bool(doc.diagnostics))
        yield _sse_frame(
            "complete",
            {
                "event": "complete",
                "result": {
                    "original": doc.original,
                    "devanagari": doc.devanagari,
                    "roman": doc.roman,
                    "status": doc.overall_status,
                    "warnings": doc.warnings,
                    "unresolved": doc.unresolved,
                    "metadata": meta,
                    "diagnostics": doc.diagnostics,
                },
            },
        )

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
