from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router
from app.core.config import get_settings
from app.core.logging_config import setup_logging
from app.repositories.log_repository import LogRepository
from app.services.gemini_adapter import GeminiModelAdapter
from app.services.generation_service import GenerationService
from app.services.model_registry import ModelRegistry
from app.services.output_format_service import OutputFormatService
from app.services.prompt_service import PromptService
from app.services.quality_service import QualityService

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging(get_settings().log_level)
    settings = get_settings()
    if not settings.gemini_api_key.strip():
        logger.warning("GEMINI_API_KEY is empty: /generate will fail until configured")

    repo = LogRepository(settings.database_path)
    repo.init_schema()
    conn = repo.connect()

    registry = ModelRegistry(settings)
    adapter = GeminiModelAdapter(settings)
    prompts = PromptService(settings)
    formatter = OutputFormatService()
    quality = QualityService()
    generation = GenerationService(
        settings=settings,
        registry=registry,
        adapter=adapter,
        prompts=prompts,
        formatter=formatter,
        quality=quality,
        logs=repo,
        db_conn=conn,
    )

    app.state.settings = settings
    app.state.db_conn = conn
    app.state.log_repository = repo
    app.state.model_registry = registry
    app.state.prompt_service = prompts
    app.state.generation_service = generation

    logger.info(
        "Observability API ready default_model=%s db=%s",
        settings.default_model,
        settings.database_path,
    )
    yield
    conn.close()


app = FastAPI(
    title="LLMLens API",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(router)


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "llm-observability", "docs": "/docs"}
