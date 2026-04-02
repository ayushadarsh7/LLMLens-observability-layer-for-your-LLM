from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from app.api.deps import DbConn, GenSvc, LogRepo, get_prompt_service
from app.core.config import Settings
from app.schemas.errors import ErrorResponse
from app.schemas.generate import GenerateRequest, GenerateResponse
from app.schemas.interaction_log import InteractionLogRead
from app.services.generation_service import GenerationFailedError
from app.services.model_registry import ModelRegistry

router = APIRouter()


@router.post("/generate", response_model=None)
def generate(body: GenerateRequest, gen: GenSvc) -> GenerateResponse | JSONResponse:
    try:
        return gen.generate(body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except GenerationFailedError as e:
        return JSONResponse(
            status_code=502,
            content=ErrorResponse(
                error_code="generation_failed",
                message=str(e),
                retryable=e.retryable,
                trace_id=e.trace_id,
            ).model_dump(),
        )


@router.get("/logs", response_model=list[InteractionLogRead])
def logs(log_repo: LogRepo, conn: DbConn, limit: int = 100, offset: int = 0) -> list[InteractionLogRead]:
    return log_repo.list_logs(conn, limit=min(limit, 500), offset=offset)


@router.get("/failures", response_model=list[InteractionLogRead])
def failures(log_repo: LogRepo, conn: DbConn, limit: int = 100, offset: int = 0) -> list[InteractionLogRead]:
    return log_repo.list_failures(conn, limit=min(limit, 500), offset=offset)


@router.get("/metrics")
def metrics(log_repo: LogRepo, conn: DbConn) -> dict:
    return log_repo.metrics(conn)


@router.get("/models")
def models(request: Request) -> dict:
    settings: Settings = request.app.state.settings
    reg: ModelRegistry = request.app.state.model_registry
    return {
        "default_model": settings.default_model,
        "fallback_model": settings.fallback_model,
        "escalation_model": settings.escalation_model,
        "allowed_models": sorted(reg.allowed_models),
        "features": {
            "auto_escalation": settings.enable_auto_escalation,
            "json_repair": settings.enable_json_repair,
            "response_cache": settings.enable_response_cache,
        },
    }


@router.get("/prompts")
def prompts(request: Request) -> list[dict]:
    return get_prompt_service(request).list_catalog()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
