from __future__ import annotations

import logging
import time
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.core.config import Settings
from app.schemas.enums import ProviderErrorClass, ResponseFormat
from app.schemas.execution import ExecutionResult

logger = logging.getLogger(__name__)


def _classify_api_error(exc: genai_errors.APIError) -> ProviderErrorClass:
    code = getattr(exc, "code", None) or 0
    if code == 429:
        return ProviderErrorClass.rate_limit
    if code in (408, 499):
        return ProviderErrorClass.timeout
    if 400 <= int(code) < 500:
        return ProviderErrorClass.invalid_request
    if int(code) >= 500:
        return ProviderErrorClass.provider_error
    return ProviderErrorClass.unknown


def _classify_generic(exc: BaseException) -> ProviderErrorClass:
    name = type(exc).__name__.lower()
    if "timeout" in name:
        return ProviderErrorClass.timeout
    return ProviderErrorClass.unknown


class GeminiModelAdapter:
    """Centralized Gemini calls with retries and normalized ExecutionResult."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = genai.Client(api_key=settings.gemini_api_key)

    def _build_config(
        self,
        system_instruction: str | None,
        response_format: ResponseFormat,
        json_schema: dict[str, Any] | None,
    ) -> types.GenerateContentConfig | None:
        kw: dict[str, Any] = {}
        if system_instruction:
            kw["system_instruction"] = system_instruction
        if response_format == ResponseFormat.json_object:
            kw["response_mime_type"] = "application/json"
            if json_schema:
                kw["response_json_schema"] = json_schema
        if not kw:
            return None
        return types.GenerateContentConfig(**kw)

    def generate(
        self,
        *,
        model_id: str,
        user_text: str,
        system_instruction: str | None,
        response_format: ResponseFormat,
        json_schema: dict[str, Any] | None = None,
    ) -> ExecutionResult:
        config = self._build_config(system_instruction, response_format, json_schema)
        last_err: str | None = None
        last_class = ProviderErrorClass.unknown
        attempts = 0
        delay = self._settings.retry_base_delay_seconds

        for attempt in range(1, self._settings.max_retries + 1):
            attempts = attempt
            start = time.perf_counter()
            try:
                resp = self._client.models.generate_content(
                    model=model_id,
                    contents=user_text,
                    config=config,
                )
                elapsed_ms = int((time.perf_counter() - start) * 1000)
                text = getattr(resp, "text", None) or ""
                if not text and resp.candidates:
                    parts = []
                    for c in resp.candidates:
                        if c.content and c.content.parts:
                            for p in c.content.parts:
                                if getattr(p, "text", None):
                                    parts.append(p.text)
                    text = "".join(parts)

                usage = getattr(resp, "usage_metadata", None)
                pt = getattr(usage, "prompt_token_count", None) if usage else None
                ct = getattr(usage, "candidates_token_count", None) if usage else None

                return ExecutionResult(
                    text=text or None,
                    model_id=model_id,
                    latency_ms=elapsed_ms,
                    prompt_tokens=pt,
                    completion_tokens=ct,
                    provider_error_class=ProviderErrorClass.none,
                    error_message=None,
                    attempt_count=attempts,
                )
            except genai_errors.APIError as e:
                elapsed_ms = int((time.perf_counter() - start) * 1000)
                last_err = str(e.message or e)
                last_class = _classify_api_error(e)
                logger.warning(
                    "Gemini APIError model=%s attempt=%s class=%s %s",
                    model_id,
                    attempt,
                    last_class,
                    last_err,
                )
                retryable = last_class in (
                    ProviderErrorClass.rate_limit,
                    ProviderErrorClass.provider_error,
                    ProviderErrorClass.timeout,
                    ProviderErrorClass.unknown,
                )
                if retryable and attempt < self._settings.max_retries:
                    time.sleep(delay)
                    delay = min(delay * 2, 8.0)
                    continue
                return ExecutionResult(
                    text=None,
                    model_id=model_id,
                    latency_ms=elapsed_ms,
                    provider_error_class=last_class,
                    error_message=last_err,
                    attempt_count=attempts,
                )
            except Exception as e:  # noqa: BLE001
                elapsed_ms = int((time.perf_counter() - start) * 1000)
                last_err = str(e)
                last_class = _classify_generic(e)
                logger.exception("Gemini unexpected error model=%s", model_id)
                if attempt < self._settings.max_retries:
                    time.sleep(delay)
                    delay = min(delay * 2, 8.0)
                    continue
                return ExecutionResult(
                    text=None,
                    model_id=model_id,
                    latency_ms=elapsed_ms,
                    provider_error_class=last_class,
                    error_message=last_err,
                    attempt_count=attempts,
                )

        return ExecutionResult(
            text=None,
            model_id=model_id,
            latency_ms=0,
            provider_error_class=last_class,
            error_message=last_err,
            attempt_count=attempts,
        )
