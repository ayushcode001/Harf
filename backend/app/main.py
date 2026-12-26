"""FastAPI application entrypoint for Harf."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.page import router as page_router
from app.api.transliterate import router as transliterate_router
from app.config import get_settings


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="Harf API",
        description="Context-aware Urdu poetry transliteration into Devanagari and Roman Urdu.",
        version="0.1.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    app.include_router(health_router, prefix="/api")
    app.include_router(transliterate_router, prefix="/api")
    app.include_router(page_router, prefix="/api")
    return app


app = create_app()
