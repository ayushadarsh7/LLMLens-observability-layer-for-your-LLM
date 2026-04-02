from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.schemas.enums import InteractionStatus, ProviderErrorClass, QualityTag, ResponseFormat


class InteractionLogRecord(BaseModel):
    trace_id: str
    status: InteractionStatus
    model_id: str
    rendered_prompt: str
    system_instruction: str | None = None
    raw_output: str | None = None
    formatted_output: str | None = None
    response_format: ResponseFormat
    json_validation_ok: bool | None = None
    latency_ms: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    error_message: str | None = None
    error_code: str | None = None
    provider_error_class: ProviderErrorClass = ProviderErrorClass.none
    quality_tag: QualityTag | None = None
    template_id: str | None = None
    template_version: str | None = None
    attempt_count: int = 1
    repair_attempted: bool = False
    fallback_used: bool = False
    client: str | None = None
    session: str | None = None
    tags: str | None = None
    request_id: str | None = None
    metadata_json: dict[str, Any] | None = None


class InteractionLogRead(BaseModel):
    id: int
    trace_id: str
    created_at: str
    status: str
    model_id: str
    rendered_prompt: str
    raw_output: str | None
    formatted_output: str | None
    response_format: str
    latency_ms: int | None
    error_message: str | None
    quality_tag: str | None
    template_id: str | None
    template_version: str | None
    client: str | None
    session: str | None
    tags: str | None
