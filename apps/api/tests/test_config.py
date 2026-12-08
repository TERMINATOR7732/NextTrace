"""Configuration validation and security posture tests."""

import pytest
from app.core.config import Settings
from app.core.logging import redact_sensitive_text
from pydantic import ValidationError


def test_settings_defaults_are_safe() -> None:
    settings = Settings(_env_file=None)
    assert settings.app_env == "development"
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.allowed_cors_origins == ["http://localhost:5173"]
    assert settings.db_pool_size >= 1


def test_settings_rejects_invalid_api_prefix() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, api_v1_prefix="api/v1")


def test_settings_rejects_non_postgres_database_url() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="sqlite:///./local.db")


def test_settings_accepts_postgres_psycopg_url() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://user:pass@localhost:5432/nexttrace_test",
    )
    assert settings.database_url is not None
    assert settings.database_url.startswith("postgresql+psycopg://")


def test_settings_rejects_wildcard_cors_in_production() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production", cors_origins="*")


def test_settings_rejects_empty_and_json_wildcard_cors_in_production() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production", cors_origins="")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="staging", cors_origins='["*"]')


def test_settings_rejects_malformed_cors_json() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production", cors_origins="[invalid")


def test_settings_rejects_invalid_log_level_and_app_env() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, log_level="VERBOSE")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="prod")  # type: ignore[arg-type]


def test_settings_rejects_invalid_pool_size() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, db_pool_size=0)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, db_pool_size="abc")  # type: ignore[arg-type]


def test_settings_parses_multiple_cors_origins() -> None:
    settings = Settings(
        _env_file=None,
        app_env="production",
        database_url="postgresql+psycopg://app:pass@db.internal:5432/nexttrace",
        cors_origins="https://app.nexttrace.example/, https://admin.nexttrace.example",
        auth_csrf_secret="k9X2mP7qR4tV8wZ1bN5cD3fG6hJ0pL9s",
    )
    assert settings.allowed_cors_origins == [
        "https://app.nexttrace.example",
        "https://admin.nexttrace.example",
    ]


def test_settings_enforces_production_cookie_and_csrf_safety() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="production",
            cors_origins="https://app.nexttrace.example",
            session_cookie_secure=False,
            auth_csrf_secret="test-csrf-secret-value-at-least-32-chars",
        )
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="production",
            cors_origins="https://app.nexttrace.example",
            auth_csrf_secret="too-short",
        )
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            session_cookie_samesite="none",
            session_cookie_secure=False,
        )
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            session_idle_timeout_seconds=3600,
            session_absolute_timeout_seconds=1800,
        )


def test_log_redaction_masks_db_passwords_and_bearer_tokens() -> None:
    raw = (
        "Failed connecting to postgresql+psycopg://admin:supersecret@db.internal:5432/app "
        "Bearer abc.def.ghi"
    )
    redacted = redact_sensitive_text(raw)
    assert "supersecret" not in redacted
    assert "abc.def.ghi" not in redacted
    assert "postgresql+psycopg://admin:***@db.internal:5432/app" in redacted
    assert "Bearer ***" in redacted
