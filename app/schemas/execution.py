from pydantic import BaseModel

from app.schemas.enums import ProviderErrorClass


class ExecutionResult(BaseModel):
    text: str | None = None
    model_id: str
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    provider_error_class: ProviderErrorClass = ProviderErrorClass.none
    error_message: str | None = None
    attempt_count: int = 1
