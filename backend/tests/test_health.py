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
    assert payload["status"] == "ok"
    assert payload["service"] == "Harf"
    assert payload["version"] == "0.1.0"
    assert payload["environment"] == "test"
    assert payload["sarvam_configured"] is False
    assert payload["live_inference_enabled"] is False
    assert payload["default_model"] == "sarvam-105b"
    assert payload["hybrid_model"] == "deepseekv4.1-flash-1017"
    assert payload["max_transliterate_chars"] == 2000
    assert payload["max_transliterate_lines"] == 20
    assert payload["doc_ai_ocr_enabled"] is False
    assert isinstance(payload["tesseract_available"], bool)
    assert isinstance(payload["tesseract_urdu_ready"], bool)
    assert payload["ocr_max_file_bytes"] == 10 * 1024 * 1024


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
