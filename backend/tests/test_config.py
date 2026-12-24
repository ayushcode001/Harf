"""Tests for backend configuration and missing credential handling."""

import pytest

from app.config import Settings


def test_missing_api_key_is_handled_safely() -> None:
    settings = Settings(_env_file=None, sarvam_api_key=None)
    assert settings.has_sarvam_api_key is False
    with pytest.raises(ValueError, match="SARVAM_API_KEY is not configured"):
        settings.get_sarvam_api_key_value()


def test_blank_api_key_normalizes_to_none() -> None:
    settings = Settings(_env_file=None, sarvam_api_key="   ")
    assert settings.has_sarvam_api_key is False


def test_secret_key_is_redacted_in_repr() -> None:
    sentinel = "sk-test-secret-do-not-expose"
    settings = Settings(_env_file=None, sarvam_api_key=sentinel)
    assert settings.has_sarvam_api_key is True
    assert sentinel not in repr(settings)
    assert sentinel not in str(settings)
    assert settings.get_sarvam_api_key_value() == sentinel


def test_cors_origins_parsing() -> None:
    settings = Settings(
        _env_file=None,
        cors_origins="http://localhost:5173, http://127.0.0.1:5173 ,",
    )
    assert settings.cors_origin_list == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
