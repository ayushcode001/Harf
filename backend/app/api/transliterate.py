"""Production-facing `POST /api/transliterate` endpoint (M5)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.config import PROJECT_ROOT, Settings, get_settings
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


def get_lexical_store() -> LexicalStore:
    return _get_default_store()


def get_optional_provider(settings: Settings = Depends(get_settings)) -> SarvamClient | None:
    if not settings.allow_live_inference or not settings.has_sarvam_api_key:
        return None
    return SarvamClient(settings)


@router.post("/transliterate", response_model=TransliterateResponse)
async def transliterate_endpoint(
    payload: TransliterateRequest,
    settings: Settings = Depends(get_settings),
    store: LexicalStore = Depends(get_lexical_store),
    provider: SarvamClient | None = Depends(get_optional_provider),
) -> TransliterateResponse:
    """Transliterate Urdu poetry into Devanagari and Roman Urdu via the hybrid engine."""
    raw = payload.text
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

    requested_mode = PipelineMode(payload.mode)
    if requested_mode in {PipelineMode.HYBRID, PipelineMode.HYBRID_PRISM} and (
        not settings.allow_live_inference or provider is None
    ):
        raise HTTPException(
            status_code=503,
            detail="Live inference is disabled or unconfigured on this server. Use mode='offline'.",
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
        experiment_id="api_transliterate",
    )
    return TransliterateResponse(
        original=doc.original,
        devanagari=doc.devanagari,
        roman=doc.roman,
        status=doc.overall_status,
        warnings=doc.warnings,
        unresolved=doc.unresolved,
        metadata=doc.metadata,
        diagnostics=doc.diagnostics,
    )
