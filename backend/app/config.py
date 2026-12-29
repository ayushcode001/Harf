"""Server-side application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Typed configuration for the Harf backend.

    Secrets are wrapped in SecretStr so they cannot leak into logs, reprs,
    or exception tracebacks.
    """

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Harf"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    log_level: str = "INFO"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    sarvam_api_key: SecretStr | None = Field(default=None)
    sarvam_api_base_url: str = "https://api.sarvam.ai/v2"
    sarvam_default_model: str = "sarvam-105b"
    hybrid_default_model: str = "deepseekv4.1-flash-1017"
    sarvam_timeout_seconds: float = Field(default=30.0, gt=0.0, le=120.0)
    allow_live_inference: bool = False
    hybrid_strategy: Literal["legacy_hybrid", "model_first_a3"] = "legacy_hybrid"
    a3_batch_strategy: Literal["B0", "B1", "B2", "B3", "B4", "B5"] = "B5"
    a3_batch_shers: int = Field(default=2, ge=1, le=20)
    a3_max_concurrency: int = Field(default=2, ge=1, le=4)
    a3_cache_enabled: bool = True
    a3_cache_max_entries: int = Field(default=256, ge=1, le=2048)
    a3_cache_ttl_seconds: int = Field(default=86_400, ge=60, le=604_800)
    enable_contrastive_boundary: bool = True
    max_contrastive_calls: int = Field(default=12, ge=0, le=32)
    enable_prism_boundary: bool = False
    enable_morph_candidates: bool = False
    dedupe_canonical_roman: bool = False
    max_document_contrastive_calls: int = Field(default=24, ge=0, le=96)
    max_transliterate_chars: int = Field(default=2000, gt=0, le=10000)
    max_transliterate_lines: int = Field(default=20, gt=0, le=100)
    allow_document_ocr: bool = False
    tesseract_cmd: str | None = None
    tessdata_dir: str = "local_cache/tessdata"
    ocr_max_file_bytes: int = Field(default=10 * 1024 * 1024, gt=0, le=25 * 1024 * 1024)
    ocr_max_dimension: int = Field(default=4096, gt=0, le=8192)
    ocr_cost_per_page_inr: float = Field(default=0.50, ge=0.0, le=10.0)
    page_chunk_max_lines: int = Field(default=2, gt=0, le=20)
    page_chunk_max_chars: int = Field(default=600, gt=0, le=2000)
    page_chunk_pacing_seconds: float = Field(default=0.5, ge=0.0, le=5.0)
    lexicon_db_path: str = "local_cache/lexicon.sqlite3"
    seed_lexicon_path: str = "data/lexicon/seed_urdu_lexicon.json"

    usage_db_path: str = "local_cache/harf_usage.sqlite3"

    @field_validator("sarvam_api_key", mode="before")
    @classmethod
    def _empty_key_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def has_sarvam_api_key(self) -> bool:
        """Return True when a non-empty Sarvam API key is configured."""
        return bool(self.sarvam_api_key and self.sarvam_api_key.get_secret_value().strip())

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def get_sarvam_api_key_value(self) -> str:
        """Return the raw API key for server-side provider calls only."""
        if not self.has_sarvam_api_key or self.sarvam_api_key is None:
            raise ValueError("SARVAM_API_KEY is not configured in the server environment.")
        return self.sarvam_api_key.get_secret_value().strip()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
