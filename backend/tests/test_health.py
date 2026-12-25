"""Tests for the FastAPI health endpoint."""

from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app


def test_health_endpoint_without_credentials() -> None:
    def override_settings() -> Settings:
        return Settings(_env_file=None, sarvam_api_key=None, app_env="test")

    app.dependency_overrides[get_settings] = override_settings
    try:
        client = TestClient(app)
        response = client.get("/api/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload == {
        "status": "ok",
        "service": "Harf",
        "version": "0.1.0",
        "environment": "test",
        "sarvam_configured": False,
        "live_inference_enabled": False,
        "default_model": "sarvam-105b",
        "hybrid_model": "deepseekv4.1-flash-1017",
        "max_transliterate_chars": 2000,
        "max_transliterate_lines": 20,
    }


def test_health_endpoint_never_leaks_api_key() -> None:
    sentinel = "sk-health-leak-check-value"

    def override_settings() -> Settings:
        return Settings(_env_file=None, sarvam_api_key=sentinel, app_env="test")

    app.dependency_overrides[get_settings] = override_settings
    try:
        client = TestClient(app)
        response = client.get("/api/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["sarvam_configured"] is True
    assert sentinel not in response.text
