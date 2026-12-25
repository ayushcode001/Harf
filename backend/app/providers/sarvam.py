"""Minimal server-side provider wrapper for Sarvam AI (Chat Completions V2)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError

from app.config import Settings
from app.schemas.common import UsageRecord

# Verified introductory pricing (INR per 1M tokens, excluding GST) from docs.sarvam.ai.
# Models not listed here return estimated_cost_inr=None rather than guessing.
MODEL_PRICING_INR_PER_1M: dict[str, dict[str, float]] = {
    "sarvam-105b": {"input": 10.0, "cached_input": 0.25, "output": 25.0},
    "sarvam-105b-conversations": {"input": 10.0, "cached_input": 0.25, "output": 25.0},
    "sarvam-prism": {"input": 4.0, "cached_input": 4.0, "output": 0.0},
    "deepseekv4.1-flash-1017": {"input": 14.0, "cached_input": 14.0, "output": 55.0},
    "deepseekv4.1-flash-1214": {"input": 14.0, "cached_input": 14.0, "output": 55.0},
}


class SarvamProviderError(RuntimeError):
    """Sanitised error raised when a Sarvam API call fails.

    Never embeds API keys, request headers, or raw credential material.
    """

    def __init__(
        self,
        message: str,
        *,
        error_type: str = "provider_error",
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.error_type = error_type
        self.status_code = status_code


@dataclass(frozen=True)
class ChatCompletionResult:
    """Structured result of a single non-streaming Chat Completions V2 call."""

    model: str
    content: str
    usage: UsageRecord
    finish_reason: str | None = None
    reasoning_tokens: int = 0


@dataclass(frozen=True)
class DecisionsResult:
    """Structured result of a single Sarvam Prism Decisions API call."""

    model: str
    answers: dict[str, Any]
    usage: UsageRecord


def estimate_cost_inr(
    model_id: str,
    input_tokens: int,
    output_tokens: int,
    cached_input_tokens: int = 0,
) -> float | None:
    """Estimate INR cost (ex-GST) when official per-token pricing is verified."""
    pricing = MODEL_PRICING_INR_PER_1M.get(model_id)
    if pricing is None:
        return None
    billable_input = max(input_tokens - cached_input_tokens, 0)
    cost = (
        (billable_input / 1_000_000) * pricing["input"]
        + (cached_input_tokens / 1_000_000) * pricing["cached_input"]
        + (output_tokens / 1_000_000) * pricing["output"]
    )
    return round(cost, 8)


def _extract_cached_tokens(usage_obj: Any) -> int:
    details = getattr(usage_obj, "prompt_tokens_details", None)
    if details is None:
        return 0
    cached = getattr(details, "cached_tokens", 0)
    return int(cached) if isinstance(cached, int) and cached >= 0 else 0


def _extract_reasoning_tokens(usage_obj: Any) -> int:
    details = getattr(usage_obj, "completion_tokens_details", None)
    if details is None:
        return 0
    reasoning = getattr(details, "reasoning_tokens", 0)
    return int(reasoning) if isinstance(reasoning, int) and reasoning >= 0 else 0


class SarvamClient:
    """Thin wrapper over the official sarvamai SDK with strict safety defaults."""

    def __init__(
        self,
        settings: Settings,
        *,
        sdk_client: Any | None = None,
    ) -> None:
        self._settings = settings
        self._sdk_client = sdk_client

    def _get_client(self) -> Any:
        if self._sdk_client is not None:
            return self._sdk_client
        api_key = self._settings.get_sarvam_api_key_value()
        self._sdk_client = SarvamAI(
            api_subscription_key=api_key,
            timeout=self._settings.sarvam_timeout_seconds,
        )
        return self._sdk_client

    def complete_chat(
        self,
        *,
        messages: list[dict[str, str]],
        model: str | None = None,
        max_tokens: int = 256,
        temperature: float = 0.0,
        experiment_id: str = "unspecified",
        reasoning_effort: str | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> ChatCompletionResult:
        """Run one non-streaming V2 chat completion with explicit timeout and no auto-retry."""
        target_model = model or self._settings.sarvam_default_model
        timeout_seconds = max(1, int(self._settings.sarvam_timeout_seconds))

        client = self._get_client()
        kwargs: dict[str, Any] = {
            "model": target_model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
            "request_options": {
                "timeout_in_seconds": timeout_seconds,
                "max_retries": 0,
            },
        }
        if reasoning_effort is not None:
            kwargs["reasoning_effort"] = reasoning_effort
        if response_format is not None:
            kwargs["response_format"] = response_format

        started = time.perf_counter()
        try:
            response = client.chat.completions_v2(**kwargs)
        except ApiError as exc:
            status_code = getattr(exc, "status_code", None)
            if status_code in (401, 403):
                raise SarvamProviderError(
                    "Authentication failed with Sarvam API (check SARVAM_API_KEY).",
                    error_type="auth_error",
                    status_code=status_code,
                ) from None
            if status_code == 429:
                raise SarvamProviderError(
                    "Rate limit exceeded on Sarvam API (HTTP 429).",
                    error_type="rate_limit",
                    status_code=status_code,
                ) from None
            raise SarvamProviderError(
                f"Sarvam API request failed (HTTP {status_code}).",
                error_type="api_error",
                status_code=status_code,
            ) from None
        except TimeoutError:
            raise SarvamProviderError(
                "Sarvam API request timed out.",
                error_type="timeout",
            ) from None
        except Exception as exc:  # noqa: BLE001
            raise SarvamProviderError(
                f"Sarvam API call failed ({type(exc).__name__}).",
                error_type="unexpected_error",
            ) from None

        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        choices = getattr(response, "choices", None) or []
        if not choices:
            raise SarvamProviderError(
                "Sarvam API returned no completion choices.",
                error_type="empty_response",
            )

        choice = choices[0]
        finish_reason = getattr(choice, "finish_reason", None)
        message_obj = getattr(choice, "message", None)
        content = getattr(message_obj, "content", None) or ""
        usage_obj = getattr(response, "usage", None)
        input_tokens = int(getattr(usage_obj, "prompt_tokens", 0) or 0)
        output_tokens = int(getattr(usage_obj, "completion_tokens", 0) or 0)
        cached_tokens = _extract_cached_tokens(usage_obj)
        reasoning_tokens = _extract_reasoning_tokens(usage_obj)
        resolved_model = str(getattr(response, "model", None) or target_model)

        usage_record = UsageRecord(
            provider="sarvam",
            model_id=resolved_model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_inr=estimate_cost_inr(
                resolved_model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cached_input_tokens=cached_tokens,
            ),
            timestamp=datetime.now(UTC),
            experiment_id=experiment_id,
            success=True,
            latency_ms=latency_ms,
        )

        return ChatCompletionResult(
            model=resolved_model,
            content=str(content),
            usage=usage_record,
            finish_reason=str(finish_reason) if finish_reason is not None else None,
            reasoning_tokens=reasoning_tokens,
        )

    def decide(
        self,
        *,
        state: str | dict[str, Any],
        questions: dict[str, Any],
        model: str = "sarvam-prism",
        experiment_id: str = "unspecified",
    ) -> DecisionsResult:
        """Run one Sarvam Prism Decisions API call with explicit timeout and no auto-retry."""
        timeout_seconds = max(1, int(self._settings.sarvam_timeout_seconds))
        client = self._get_client()
        started = time.perf_counter()
        try:
            response = client.decisions.create(
                model=model,
                state=state,
                questions=questions,
                request_options={"timeout_in_seconds": timeout_seconds, "max_retries": 0},
            )
        except ApiError as exc:
            status_code = getattr(exc, "status_code", None)
            if status_code in (401, 403):
                raise SarvamProviderError(
                    "Authentication failed with Sarvam Decisions API.",
                    error_type="auth_error",
                    status_code=status_code,
                ) from None
            if status_code == 429:
                raise SarvamProviderError(
                    "Rate limit exceeded on Sarvam Decisions API (HTTP 429).",
                    error_type="rate_limit",
                    status_code=status_code,
                ) from None
            raise SarvamProviderError(
                f"Sarvam Decisions API failed (HTTP {status_code}).",
                error_type="api_error",
                status_code=status_code,
            ) from None
        except TimeoutError:
            raise SarvamProviderError(
                "Sarvam Decisions API request timed out.",
                error_type="timeout",
            ) from None
        except Exception as exc:  # noqa: BLE001
            raise SarvamProviderError(
                f"Sarvam Decisions API call failed ({type(exc).__name__}).",
                error_type="unexpected_error",
            ) from None

        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        usage_obj = getattr(response, "usage", None)
        input_tokens = int(getattr(usage_obj, "input_tokens", 0) or 0)
        output_tokens = int(getattr(usage_obj, "output_tokens", 0) or 0)
        raw_answers = getattr(response, "answers", None) or {}
        answers = {
            k: v.model_dump(mode="json") if hasattr(v, "model_dump") else v
            for k, v in raw_answers.items()
        }
        resolved_model = str(getattr(response, "model", None) or model)
        usage_record = UsageRecord(
            provider="sarvam",
            model_id=resolved_model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_inr=estimate_cost_inr(
                resolved_model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            ),
            timestamp=datetime.now(UTC),
            experiment_id=experiment_id,
            success=True,
            latency_ms=latency_ms,
        )
        return DecisionsResult(model=resolved_model, answers=answers, usage=usage_record)
