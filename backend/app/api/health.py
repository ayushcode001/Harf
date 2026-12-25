"""Health check API route."""

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Report service health without exposing secrets or configuration values."""
    return HealthResponse(
        environment=settings.app_env,
        sarvam_configured=settings.has_sarvam_api_key,
        live_inference_enabled=settings.allow_live_inference and settings.has_sarvam_api_key,
        default_model=settings.sarvam_default_model,
        hybrid_model=settings.hybrid_default_model,
        max_transliterate_chars=settings.max_transliterate_chars,
        max_transliterate_lines=settings.max_transliterate_lines,
    )
