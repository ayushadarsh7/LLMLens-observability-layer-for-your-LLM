from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    error_code: str
    message: str
    retryable: bool = False
    trace_id: str | None = None
    detail: str | None = Field(default=None, description="Optional technical detail")
