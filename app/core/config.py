from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv
from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    )
    database_path: str = Field(
        default="./data/observability.db",
        validation_alias=AliasChoices("DATABASE_PATH", "database_path"),
    )

    default_model: str = Field(
        default="gemini-2.5-flash-lite",
        validation_alias="GEMINI_DEFAULT_MODEL",
    )
    fallback_model: str = Field(
        default="gemini-2.5-flash",
        validation_alias="GEMINI_FALLBACK_MODEL",
    )
    escalation_model: str = Field(
        default="gemini-2.5-flash",
        validation_alias="GEMINI_ESCALATION_MODEL",
    )

    model_allowlist: str = Field(default="", validation_alias="GEMINI_MODEL_ALLOWLIST")

    max_retries: int = Field(default=3, validation_alias="GEMINI_MAX_RETRIES")
    retry_base_delay_seconds: float = Field(default=0.5, validation_alias="GEMINI_RETRY_BASE_DELAY")
    request_timeout_seconds: float = Field(default=120.0, validation_alias="GEMINI_REQUEST_TIMEOUT")

    enable_response_cache: bool = Field(default=False, validation_alias="ENABLE_RESPONSE_CACHE")
    response_cache_ttl_seconds: int = Field(default=60, validation_alias="RESPONSE_CACHE_TTL_SECONDS")

    enable_auto_escalation: bool = Field(default=False, validation_alias="ENABLE_AUTO_ESCALATION")
    enable_json_repair: bool = Field(default=True, validation_alias="ENABLE_JSON_REPAIR")

    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")

    prompts_dir: str = Field(
        default="prompts",
        validation_alias=AliasChoices("PROMPTS_DIR", "prompts_dir"),
    )

    @model_validator(mode="after")
    def legacy_env_api_key(self) -> Settings:
        if not self.gemini_api_key.strip():
            self.gemini_api_key = (
                os.environ.get("google-api-key")
                or os.environ.get("GOOGLE_API_KEY")
                or os.environ.get("GEMINI_API_KEY")
                or ""
            )
        return self

    @field_validator("model_allowlist", mode="before")
    @classmethod
    def strip_allowlist(cls, v: str | None) -> str:
        if v is None:
            return ""
        return str(v).strip()

    def allowed_models_set(self) -> set[str]:
        if self.model_allowlist:
            return {m.strip() for m in self.model_allowlist.split(",") if m.strip()}
        return {
            self.default_model,
            self.fallback_model,
            self.escalation_model,
            "gemini-2.0-flash",
            "gemini-2.0-flash-lite",
            "gemini-2.0-flash-preview-image-generation",
            "gemini-2.5-flash",
            "gemini-2.5-flash-lite",
            "gemini-2.5-flash-preview-04-17",
            "gemini-2.5-pro",
            "gemini-3-pro-preview",
            "gemini-3-flash-preview",
            "gemini-3-flash-lite-preview",
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
