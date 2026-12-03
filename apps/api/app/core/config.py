"""Centralized environment-based configuration using Pydantic Settings."""

import json
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and optional local .env."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = Field(default="NextTrace", min_length=1, max_length=64)
    api_v1_prefix: str = Field(default="/api/v1", min_length=2, max_length=32)

    database_url: str | None = Field(default=None)
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=50)
    db_pool_timeout_seconds: int = Field(default=10, ge=1, le=60)
    db_pool_recycle_seconds: int = Field(default=1800, ge=60, le=86400)

    cors_origins: str = Field(default="http://localhost:5173")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    @field_validator("api_v1_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.startswith("/"):
            raise ValueError("API_V1_PREFIX must start with '/'")
        if cleaned != "/" and cleaned.endswith("/"):
            cleaned = cleaned.rstrip("/")
        return cleaned

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        allowed_prefixes = ("postgresql+psycopg://", "postgresql://")
        if not cleaned.startswith(allowed_prefixes):
            raise ValueError(
                "DATABASE_URL must use a PostgreSQL scheme (postgresql+psycopg:// or postgresql://)"
            )
        return cleaned

    @property
    def allowed_cors_origins(self) -> list[str]:
        """Parse comma-separated or JSON array CORS origins into normalized entries."""
        raw = self.cors_origins.strip()
        if not raw:
            return []
        if raw.startswith("["):
            parsed = json.loads(raw)
            if not isinstance(parsed, list) or not all(isinstance(item, str) for item in parsed):
                raise ValueError("CORS_ORIGINS JSON value must be a list of strings")
            return [origin.strip().rstrip("/") for origin in parsed if origin.strip()]
        return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]

    @model_validator(mode="after")
    def validate_security_posture(self) -> "Settings":
        origins = self.allowed_cors_origins
        if self.app_env in {"staging", "production"}:
            if not origins:
                raise ValueError("CORS_ORIGINS must specify explicit origins in staging/production")
            if "*" in origins:
                raise ValueError("Wildcard '*' CORS origin is forbidden in staging/production")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
