from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any

import sqlite3

from app.core.config import Settings
from app.repositories.log_repository import LogRepository
from app.schemas.enums import InteractionStatus, ProviderErrorClass, QualityTag, ResponseFormat
from app.schemas.generate import GenerateRequest, GenerateResponse
from app.schemas.interaction_log import InteractionLogRecord
from app.services.gemini_adapter import GeminiModelAdapter
from app.services.model_registry import ModelRegistry
from app.services.output_format_service import FormattedOutput, OutputFormatService
from app.services.prompt_service import PromptService
from app.services.quality_service import QualityService

logger = logging.getLogger(__name__)


class GenerationFailedError(Exception):
    def __init__(self, message: str, *, trace_id: str, retryable: bool = True) -> None:
        super().__init__(message)
        self.trace_id = trace_id
        self.retryable = retryable


@dataclass
class _CacheEntry:
    response: GenerateResponse
    expires: float


class GenerationService:
    def __init__(
        self,
        settings: Settings,
        registry: ModelRegistry,
        adapter: GeminiModelAdapter,
        prompts: PromptService,
        formatter: OutputFormatService,
        quality: QualityService,
        logs: LogRepository,
        db_conn: sqlite3.Connection,
    ) -> None:
        self._settings = settings
        self._registry = registry
        self._adapter = adapter
        self._prompts = prompts
        self._formatter = formatter
        self._quality = quality
        self._logs = logs
        self._conn = db_conn
        self._cache: dict[str, _CacheEntry] = {}

    def _cache_key(self, req: GenerateRequest, user_text: str, model_id: str) -> str:
        payload = json.dumps(
            {
                "m": model_id,
                "u": user_text,
                "f": req.response_format.value,
                "j": req.json_schema,
                "t": req.template_id,
                "tv": req.template_version,
            },
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode()).hexdigest()

    def _prune_cache(self) -> None:
        now = time.time()
        dead = [k for k, v in self._cache.items() if v.expires < now]
        for k in dead:
            del self._cache[k]

    def generate(self, req: GenerateRequest) -> GenerateResponse:
        trace_id = str(uuid.uuid4())
        try:
            rendered = self._prompts.render(
                template_id=req.template_id,
                template_version=req.template_version,
                template_variables=req.template_variables,
                raw_prompt=req.prompt,
            )
        except (KeyError, ValueError) as e:
            raise ValueError(str(e)) from e

        primary = self._registry.resolve_primary(req.model_id)
        user_text = rendered.user_text
        system = rendered.system_instruction

        if self._settings.enable_auto_escalation:
            models_to_try = self._registry.fallback_chain(primary)
        else:
            models_to_try = [primary]

        if self._settings.enable_response_cache:
            self._prune_cache()
            ck = self._cache_key(req, user_text, primary)
            hit = self._cache.get(ck)
            if hit and hit.expires > time.time():
                gr = hit.response.model_copy(update={"trace_id": trace_id})
                self._persist(
                    trace_id,
                    req,
                    rendered_user=user_text,
                    system=system,
                    model_used=gr.model_used,
                    raw_out=gr.content,
                    formatted_out=gr.content,
                    fmt=req.response_format,
                    json_ok=gr.format_valid,
                    latency_ms=0,
                    pt=gr.prompt_tokens,
                    ct=gr.completion_tokens,
                    status=InteractionStatus.success,
                    err=None,
                    pec=ProviderErrorClass.none,
                    qtag=gr.quality_tag,
                    attempts=0,
                    repair=False,
                    fallback=False,
                    extra_meta={"cache_hit": True},
                )
                return gr

        total_latency = 0
        last_exec = None
        model_used = primary
        fallback_used = False

        for idx, mid in enumerate(models_to_try):
            if idx > 0:
                fallback_used = True
            exec_res = self._adapter.generate(
                model_id=mid,
                user_text=user_text,
                system_instruction=system,
                response_format=req.response_format,
                json_schema=req.json_schema if req.response_format == ResponseFormat.json_object else None,
            )
            total_latency += exec_res.latency_ms
            last_exec = exec_res
            model_used = mid
            if exec_res.text and exec_res.provider_error_class == ProviderErrorClass.none:
                break
            if not self._settings.enable_auto_escalation:
                break

        if last_exec is None or last_exec.provider_error_class != ProviderErrorClass.none or not last_exec.text:
            pec = last_exec.provider_error_class if last_exec else ProviderErrorClass.unknown
            msg = last_exec.error_message if last_exec else "no response"
            self._persist(
                trace_id,
                req,
                rendered_user=user_text,
                system=system,
                model_used=model_used,
                raw_out=None,
                formatted_out=None,
                fmt=req.response_format,
                json_ok=False,
                latency_ms=total_latency,
                pt=last_exec.prompt_tokens if last_exec else None,
                ct=last_exec.completion_tokens if last_exec else None,
                status=InteractionStatus.failure,
                err=msg,
                pec=pec,
                qtag=QualityTag.bad,
                attempts=last_exec.attempt_count if last_exec else 0,
                repair=False,
                fallback=fallback_used,
                extra_meta=None,
            )
            raise GenerationFailedError(msg or "LLM call failed", trace_id=trace_id, retryable=pec in (ProviderErrorClass.rate_limit, ProviderErrorClass.provider_error, ProviderErrorClass.timeout))

        primary_llm_text = last_exec.text or ""
        formatted = self._formatter.process(primary_llm_text, req.response_format, req.json_schema)
        repair_attempted = False
        token_exec = last_exec

        if (
            req.response_format == ResponseFormat.json_object
            and not formatted.valid
            and self._settings.enable_json_repair
        ):
            repair_attempted = True
            esc = self._registry.escalation_model()
            self._registry.assert_allowed(esc)
            repair_user = (
                "Return ONLY valid JSON (no markdown fences) matching this JSON Schema:\n"
                f"{json.dumps(req.json_schema or {}, indent=2)}\n\n"
                "Fix the following content into valid JSON:\n"
                f"{primary_llm_text}"
            )
            repair_res = self._adapter.generate(
                model_id=esc,
                user_text=repair_user,
                system_instruction="You output strictly valid JSON only.",
                response_format=ResponseFormat.json_object,
                json_schema=req.json_schema,
            )
            total_latency += repair_res.latency_ms
            if repair_res.text:
                formatted = self._formatter.process(repair_res.text, req.response_format, req.json_schema)
                if esc != model_used:
                    fallback_used = True
                model_used = esc
                token_exec = repair_res

        final_text = formatted.formatted_text if formatted.valid else (formatted.formatted_text or token_exec.text)
        content_for_quality = final_text if formatted.valid else primary_llm_text
        qtag = self._quality.classify(content_for_quality)

        if req.response_format == ResponseFormat.json_object:
            status = InteractionStatus.success if formatted.valid else InteractionStatus.failure
        else:
            status = InteractionStatus.success if primary_llm_text.strip() else InteractionStatus.failure

        self._persist(
            trace_id,
            req,
            rendered_user=user_text,
            system=system,
            model_used=model_used,
            raw_out=primary_llm_text,
            formatted_out=formatted.formatted_text,
            fmt=req.response_format,
            json_ok=formatted.valid,
            latency_ms=total_latency,
            pt=token_exec.prompt_tokens,
            ct=token_exec.completion_tokens,
            status=status,
            err=formatted.validation_error if not formatted.valid and req.response_format == ResponseFormat.json_object else None,
            pec=ProviderErrorClass.none,
            qtag=qtag,
            attempts=token_exec.attempt_count,
            repair=repair_attempted,
            fallback=fallback_used,
            extra_meta={"format_error": formatted.validation_error} if formatted.validation_error else None,
        )

        if status == InteractionStatus.failure:
            msg = (
                (formatted.validation_error or "invalid structured output")
                if req.response_format == ResponseFormat.json_object
                else "empty or unusable model output"
            )
            raise GenerationFailedError(msg, trace_id=trace_id, retryable=False)

        gr = GenerateResponse(
            content=final_text,
            parsed_json=formatted.parsed_json,
            model_used=model_used,
            latency_ms=total_latency,
            prompt_tokens=token_exec.prompt_tokens,
            completion_tokens=token_exec.completion_tokens,
            quality_tag=qtag,
            trace_id=trace_id,
            template_id=rendered.template_id,
            template_version=rendered.template_version,
            response_format=req.response_format,
            format_valid=formatted.valid,
            repair_attempted=repair_attempted,
            fallback_model_used=fallback_used,
        )

        if self._settings.enable_response_cache and status == InteractionStatus.success:
            ck = self._cache_key(req, user_text, primary)
            self._cache[ck] = _CacheEntry(
                response=gr.model_copy(update={"trace_id": "cached"}),
                expires=time.time() + self._settings.response_cache_ttl_seconds,
            )

        return gr

    def _persist(
        self,
        trace_id: str,
        req: GenerateRequest,
        *,
        rendered_user: str,
        system: str | None,
        model_used: str,
        raw_out: str | None,
        formatted_out: str | None,
        fmt: ResponseFormat,
        json_ok: bool | None,
        latency_ms: int,
        pt: int | None,
        ct: int | None,
        status: InteractionStatus,
        err: str | None,
        pec: ProviderErrorClass,
        qtag: QualityTag | None,
        attempts: int,
        repair: bool,
        fallback: bool,
        extra_meta: dict[str, Any] | None,
    ) -> None:
        tags = ",".join(req.tags) if req.tags else None
        rec = InteractionLogRecord(
            trace_id=trace_id,
            status=status,
            model_id=model_used,
            rendered_prompt=rendered_user,
            system_instruction=system,
            raw_output=raw_out,
            formatted_output=formatted_out,
            response_format=fmt,
            json_validation_ok=json_ok,
            latency_ms=latency_ms,
            prompt_tokens=pt,
            completion_tokens=ct,
            error_message=err,
            error_code=(
                "invalid_output"
                if status == InteractionStatus.failure and req.response_format == ResponseFormat.json_object
                else ("generation_failed" if status == InteractionStatus.failure else None)
            ),
            provider_error_class=pec,
            quality_tag=qtag,
            template_id=req.template_id,
            template_version=req.template_version,
            attempt_count=max(1, attempts),
            repair_attempted=repair,
            fallback_used=fallback,
            client=req.client,
            session=req.session,
            tags=tags,
            request_id=req.request_id,
            metadata_json=extra_meta,
        )
        try:
            self._logs.insert(self._conn, rec)
        except Exception:  # noqa: BLE001
            logger.exception("Failed to persist interaction trace_id=%s", trace_id)
