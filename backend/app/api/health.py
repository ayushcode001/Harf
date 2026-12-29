"""Health check API route."""

from fastapi import APIRouter, Depends

from app.config import PROJECT_ROOT, Settings, get_settings
from app.ocr.tesseract_local import is_tesseract_urdu_ready
from app.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Report service health without exposing secrets or configuration values."""
    tess_available, tess_urdu = is_tesseract_urdu_ready(
        PROJECT_ROOT / settings.tessdata_dir,
        settings.tesseract_cmd,
    )
    return HealthResponse(
        environment=settings.app_env,
        sarvam_configured=settings.has_sarvam_api_key,
        live_inference_enabled=settings.allow_live_inference and settings.has_sarvam_api_key,
        default_model=settings.sarvam_default_model,
        hybrid_model=settings.hybrid_default_model,
        hybrid_strategy=settings.hybrid_strategy,
        max_transliterate_chars=settings.max_transliterate_chars,
        max_transliterate_lines=settings.max_transliterate_lines,
        doc_ai_ocr_enabled=settings.allow_document_ocr and settings.has_sarvam_api_key,
        tesseract_available=tess_available,
        tesseract_urdu_ready=tess_urdu,
        ocr_max_file_bytes=settings.ocr_max_file_bytes,
    )
