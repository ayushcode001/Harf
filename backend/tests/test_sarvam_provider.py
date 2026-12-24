"""Offline unit tests for the Sarvam provider wrapper (mocked SDK)."""

from types import SimpleNamespace
from typing import Any

import pytest
from sarvamai.core.api_error import ApiError

from app.config import Settings
from app.providers.sarvam import (
    SarvamClient,
    SarvamProviderError,
    estimate_cost_inr,
)


class _FakeChat:
    def __init__(self, response: Any = None, error: Exception | None = None) -> None:
        self._response = response
        self._error = error
        self.last_kwargs: dict[str, Any] | None = None

    def completions_v2(self, **kwargs: Any) -> Any:
        self.last_kwargs = kwargs
        if self._error is not None:
            raise self._error
        return self._response


class _FakeSdk:
    def __init__(self, response: Any = None, error: Exception | None = None) -> None:
        self.chat = _FakeChat(response=response, error=error)


def _settings(api_key: str | None = "sk-fake-key") -> Settings:
    return Settings(_env_file=None, sarvam_api_key=api_key, sarvam_timeout_seconds=15.0)


def test_estimate_cost_inr_for_verified_and_unverified_models() -> None:
    cost = estimate_cost_inr("sarvam-105b", input_tokens=100, output_tokens=80)
    assert cost == pytest.approx(0.003, rel=1e-6)

    cached_cost = estimate_cost_inr(
        "sarvam-105b",
        input_tokens=1000,
        output_tokens=0,
        cached_input_tokens=500,
    )
    assert cached_cost == pytest.approx(0.005125, rel=1e-6)
    assert estimate_cost_inr("unknown-model", input_tokens=100, output_tokens=50) is None


def test_complete_chat_returns_structured_result_and_disables_retries() -> None:
    fake_response = SimpleNamespace(
        model="sarvam-105b",
        choices=[
            SimpleNamespace(
                finish_reason="stop",
                message=SimpleNamespace(content="jumbish-e-lab (Izafat)"),
            )
        ],
        usage=SimpleNamespace(
            prompt_tokens=40,
            completion_tokens=12,
            completion_tokens_details=SimpleNamespace(reasoning_tokens=3),
        ),
    )
    fake_sdk = _FakeSdk(response=fake_response)
    client = SarvamClient(_settings(), sdk_client=fake_sdk)

    result = client.complete_chat(
        messages=[{"role": "user", "content": "جنبش لب"}],
        max_tokens=64,
        reasoning_effort="none",
        experiment_id="unit_test",
    )

    assert result.model == "sarvam-105b"
    assert result.content == "jumbish-e-lab (Izafat)"
    assert result.finish_reason == "stop"
    assert result.reasoning_tokens == 3
    assert result.usage.input_tokens == 40
    assert result.usage.output_tokens == 12
    assert result.usage.success is True
    assert result.usage.estimated_cost_inr == pytest.approx(0.0007, rel=1e-6)
    assert fake_sdk.chat.last_kwargs is not None
    assert fake_sdk.chat.last_kwargs["reasoning_effort"] == "none"
    assert fake_sdk.chat.last_kwargs["request_options"] == {
        "timeout_in_seconds": 15,
        "max_retries": 0,
    }


@pytest.mark.parametrize(
    ("status_code", "expected_type"),
    [
        (401, "auth_error"),
        (403, "auth_error"),
        (429, "rate_limit"),
        (500, "api_error"),
    ],
)
def test_complete_chat_sanitises_api_errors(status_code: int, expected_type: str) -> None:
    sentinel = "sk-should-never-appear"
    fake_sdk = _FakeSdk(error=ApiError(status_code=status_code, body={"detail": sentinel}))
    client = SarvamClient(_settings(sentinel), sdk_client=fake_sdk)

    with pytest.raises(SarvamProviderError) as exc_info:
        client.complete_chat(messages=[{"role": "user", "content": "جنبش لب"}])

    assert exc_info.value.error_type == expected_type
    assert exc_info.value.status_code == status_code
    assert sentinel not in str(exc_info.value)


def test_complete_chat_handles_timeout_error() -> None:
    fake_sdk = _FakeSdk(error=TimeoutError("timed out"))
    client = SarvamClient(_settings(), sdk_client=fake_sdk)

    with pytest.raises(SarvamProviderError) as exc_info:
        client.complete_chat(messages=[{"role": "user", "content": "جنبش لب"}])

    assert exc_info.value.error_type == "timeout"


def test_complete_chat_without_key_raises_value_error() -> None:
    client = SarvamClient(_settings(api_key=None))
    with pytest.raises(ValueError, match="SARVAM_API_KEY is not configured"):
        client.complete_chat(messages=[{"role": "user", "content": "جنبش لب"}])


@pytest.mark.live
def test_live_sarvam_105b_smoke() -> None:
    """Opt-in live integration test (run explicitly with `-m live`)."""
    settings = Settings()
    if not settings.has_sarvam_api_key:
        pytest.skip("SARVAM_API_KEY is not configured.")

    client = SarvamClient(settings)
    result = client.complete_chat(
        messages=[{"role": "user", "content": "Reply with OK and nothing else."}],
        max_tokens=16,
        temperature=0.0,
        experiment_id="pytest_live_smoke",
    )
    assert result.usage.success is True
    assert result.content.strip() != ""
