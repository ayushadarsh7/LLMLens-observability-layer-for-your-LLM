from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.repositories.log_repository import LogRepository
from app.services.generation_service import GenerationService
from app.services.prompt_service import PromptService


def get_generation_service(request: Request) -> GenerationService:
    return request.app.state.generation_service


def get_log_repository(request: Request) -> LogRepository:
    return request.app.state.log_repository


def get_db_conn(request: Request):
    return request.app.state.db_conn


def get_prompt_service(request: Request) -> PromptService:
    return request.app.state.prompt_service


GenSvc = Annotated[GenerationService, Depends(get_generation_service)]
LogRepo = Annotated[LogRepository, Depends(get_log_repository)]
DbConn = Annotated[object, Depends(get_db_conn)]
