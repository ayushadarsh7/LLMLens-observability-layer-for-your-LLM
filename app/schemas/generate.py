from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.schemas.enums import QualityTag, ResponseFormat


class GenerateRequest(BaseModel):
    prompt: str | None = Field(default=None, description="Raw user prompt (optional if template_id is set)")
    template_id: str | None = None
    template_version: str | None = Field(default=None, description="Template version; latest if omitted")
    template_variables: dict[str, Any] = Field(default_factory=dict)
    model_id: str | None = Field(default=None, description="Gemini model id; defaults from server config")
    response_format: ResponseFormat = ResponseFormat.plain_text
    json_schema: dict[str, Any] | None = Field(
        default=None,
        description="Optional JSON Schema for json_object validation",
    )
    client: str | None = None
    session: str | None = None
    tags: list[str] = Field(default_factory=list)
    request_id: str | None = None

    @model_validator(mode="after")
    def require_prompt_or_template(self) -> GenerateRequest:
        if not self.prompt and not self.template_id:
            raise ValueError("Either prompt or template_id is required")
        return self


class GenerateResponse(BaseModel):
    content: str | None = None
    parsed_json: dict[str, Any] | None = None
    model_used: str
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    quality_tag: QualityTag
    trace_id: str
    template_id: str | None = None
    template_version: str | None = None
    response_format: ResponseFormat
    format_valid: bool = True
    repair_attempted: bool = False
    fallback_model_used: bool = False
