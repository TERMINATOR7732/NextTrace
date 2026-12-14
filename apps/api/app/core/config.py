"""Centralized environment-based configuration using Pydantic Settings."""

import json
import secrets
from functools import lru_cache
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import Field, PrivateAttr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_SECRET_MARKERS = (
    "replace_with",
    "changeme",
    "change-me",
    "placeholder",
    "secret",
    "password",
    "example",
)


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

    # Authentication & Argon2id password hashing
    argon2_time_cost: int = Field(default=3, ge=2, le=10)
    argon2_memory_cost_kib: int = Field(default=65536, ge=19456, le=262144)
    argon2_parallelism: int = Field(default=1, ge=1, le=8)
    password_min_length: int = Field(default=12, ge=8, le=64)
    password_max_length: int = Field(default=128, ge=64, le=1024)

    # Server-managed session & cookie configuration
    session_cookie_name: str = Field(default="nexttrace_session", min_length=1, max_length=64)
    session_cookie_path: str = Field(default="/", min_length=1, max_length=64)
    session_cookie_secure: bool = True
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    session_idle_timeout_seconds: int = Field(default=1800, ge=60, le=86400)
    session_absolute_timeout_seconds: int = Field(default=28800, ge=300, le=604800)

    # Session-bound CSRF configuration
    csrf_header_name: str = Field(default="X-CSRF-Token", min_length=1, max_length=64)
    auth_csrf_secret: str | None = Field(default=None)
    _ephemeral_dev_csrf_secret: str = PrivateAttr(default_factory=lambda: secrets.token_urlsafe(32))

    # Durable login throttling & proxy trust
    login_max_failed_attempts: int = Field(default=5, ge=3, le=50)
    login_attempt_window_seconds: int = Field(default=900, ge=60, le=86400)
    login_lockout_seconds: int = Field(default=300, ge=30, le=3600)
    login_attempt_retention_seconds: int = Field(default=86400, ge=3600, le=2592000)
    trust_proxy_headers: bool = False

    # Attachment storage and upload security policy
    attachment_storage_provider: Literal["local", "s3"] = "local"
    attachment_local_root: str = Field(default="./var/attachments", min_length=1, max_length=256)
    attachment_s3_bucket: str | None = Field(default=None, max_length=128)
    attachment_s3_region: str = Field(default="us-east-1", min_length=1, max_length=64)
    attachment_s3_endpoint_url: str | None = Field(default=None, max_length=256)
    attachment_s3_access_key_id: str | None = Field(default=None, max_length=128)
    attachment_s3_secret_access_key: str | None = Field(default=None, max_length=256)
    attachment_s3_use_iam_role: bool = False
    attachment_max_size_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=104857600)
    attachment_max_count_per_ticket: int = Field(default=10, ge=1, le=50)
    attachment_max_count_per_evidence: int = Field(default=10, ge=1, le=50)
    attachment_require_av_scan: bool = False

    # M12 Notification & Communication Engine
    notification_email_enabled: bool = False
    notification_email_provider: Literal["disabled", "local_dev", "smtp"] = "disabled"
    notification_smtp_host: str | None = None
    notification_smtp_port: int = Field(default=587, ge=1, le=65535)
    notification_smtp_username: str | None = None
    notification_smtp_password: str | None = None
    notification_smtp_use_tls: bool = True
    notification_smtp_from_address: str = "noreply@nexttrace.local"
    notification_smtp_timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)
    notification_worker_batch_size: int = Field(default=50, ge=1, le=500)
    notification_worker_poll_interval_seconds: int = Field(default=15, ge=1, le=300)
    notification_worker_lease_seconds: int = Field(default=60, ge=10, le=600)
    notification_worker_max_attempts: int = Field(default=5, ge=1, le=20)
    notification_sla_warning_minutes: int = Field(default=30, ge=1, le=1440)

    # M14 Worker lifecycle, security headers, request limits & rate limiting
    sla_worker_batch_size: int = Field(default=100, ge=1, le=500)
    sla_worker_poll_interval_seconds: int = Field(default=30, ge=1, le=300)
    worker_shutdown_grace_seconds: int = Field(default=15, ge=1, le=120)
    worker_heartbeat_stale_seconds: int = Field(default=120, ge=15, le=3600)
    max_request_body_bytes: int = Field(default=16 * 1024 * 1024, ge=1024, le=134217728)
    hsts_max_age_seconds: int = Field(default=31536000, ge=0, le=63072000)
    csp_policy: str = Field(
        default=(
            "default-src 'self'; script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
            "font-src 'self' data:; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        ),
        min_length=10,
        max_length=1024,
    )
    rate_limit_enabled: bool = True
    rate_limit_auth_requests: int = Field(default=20, ge=1, le=1000)
    rate_limit_auth_window_seconds: int = Field(default=60, ge=10, le=3600)
    rate_limit_ticket_create_requests: int = Field(default=30, ge=1, le=1000)
    rate_limit_ticket_create_window_seconds: int = Field(default=60, ge=10, le=3600)
    rate_limit_upload_requests: int = Field(default=30, ge=1, le=1000)
    rate_limit_upload_window_seconds: int = Field(default=60, ge=10, le=3600)
    rate_limit_diagnostic_requests: int = Field(default=20, ge=1, le=1000)
    rate_limit_diagnostic_window_seconds: int = Field(default=60, ge=10, le=3600)
    rate_limit_notification_requests: int = Field(default=60, ge=1, le=1000)
    rate_limit_notification_window_seconds: int = Field(default=60, ge=10, le=3600)
    rate_limit_agent_enroll_requests: int = Field(default=10, ge=1, le=500)
    rate_limit_agent_enroll_window_seconds: int = Field(default=60, ge=10, le=3600)
    agent_installer_path: str | None = Field(default=None, max_length=512)
    agent_installer_sha256: str | None = Field(default=None, max_length=128)
    operational_record_retention_days: int = Field(default=30, ge=1, le=3650)

    @field_validator("agent_installer_path")
    @classmethod
    def validate_agent_installer_path(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None

    @field_validator("agent_installer_sha256")
    @classmethod
    def validate_agent_installer_sha256(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not cleaned:
            return None
        if len(cleaned) != 64 or any(ch not in "0123456789abcdef" for ch in cleaned):
            raise ValueError("AGENT_INSTALLER_SHA256 must be a 64-character hex digest")
        return cleaned

    @field_validator("api_v1_prefix", "session_cookie_path")
    @classmethod
    def validate_path_prefix(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.startswith("/"):
            raise ValueError("Path prefix must start with '/'")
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
    def effective_csrf_secret(self) -> str:
        """Return configured CSRF HMAC secret or an ephemeral process-local secret in dev/test."""
        if self.auth_csrf_secret and self.auth_csrf_secret.strip():
            return self.auth_csrf_secret.strip()
        return self._ephemeral_dev_csrf_secret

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
        if self.password_max_length < self.password_min_length:
            raise ValueError("PASSWORD_MAX_LENGTH must be >= PASSWORD_MIN_LENGTH")
        if self.session_absolute_timeout_seconds < self.session_idle_timeout_seconds:
            raise ValueError(
                "SESSION_ABSOLUTE_TIMEOUT_SECONDS must be >= SESSION_IDLE_TIMEOUT_SECONDS"
            )
        if self.session_cookie_samesite == "none" and not self.session_cookie_secure:
            raise ValueError("SameSite=None requires SESSION_COOKIE_SECURE=true")

        origins = self.allowed_cors_origins
        for origin in origins:
            if origin == "*":
                continue
            parsed = urlparse(origin)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError(
                    "CORS_ORIGINS entries must be valid http:// or https:// origins without paths"
                )
            if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
                raise ValueError(
                    "CORS_ORIGINS entries must contain only scheme, host, and optional port"
                )

        if self.max_request_body_bytes < self.attachment_max_size_bytes:
            raise ValueError("MAX_REQUEST_BODY_BYTES must be >= ATTACHMENT_MAX_SIZE_BYTES")

        if self.app_env in {"staging", "production"}:
            if not self.database_url:
                raise ValueError(
                    "DATABASE_URL must be configured in staging/production"
                )
            if not origins:
                raise ValueError("CORS_ORIGINS must specify explicit origins in staging/production")
            if "*" in origins:
                raise ValueError("Wildcard '*' CORS origin is forbidden in staging/production")
            if self.app_env == "production":
                for origin in origins:
                    parsed = urlparse(origin)
                    host = (parsed.hostname or "").lower()
                    if parsed.scheme != "https":
                        raise ValueError(
                            "CORS_ORIGINS must use https:// scheme in production"
                        )
                    if host in {"localhost", "127.0.0.1", "::1"}:
                        raise ValueError(
                            "Localhost CORS_ORIGINS are forbidden in production"
                        )
            if not self.session_cookie_secure:
                raise ValueError("SESSION_COOKIE_SECURE must be true in staging/production")
            secret = (self.auth_csrf_secret or "").strip()
            if len(secret) < 32:
                raise ValueError(
                    "AUTH_CSRF_SECRET must be at least 32 characters in staging/production"
                )
            lowered_secret = secret.lower()
            if (
                any(marker in lowered_secret for marker in _INSECURE_SECRET_MARKERS)
                or len(set(secret)) < 8
            ):
                raise ValueError(
                    "AUTH_CSRF_SECRET must be a high-entropy random secret in staging/production"
                )
            if self.notification_email_provider == "local_dev":
                raise ValueError(
                    "NOTIFICATION_EMAIL_PROVIDER=local_dev is forbidden in staging/production"
                )
            if self.notification_email_enabled and self.notification_email_provider == "smtp":
                if not (self.notification_smtp_host or "").strip():
                    raise ValueError(
                        "NOTIFICATION_SMTP_HOST is required when SMTP email is enabled"
                    )
                if not self.notification_smtp_use_tls:
                    raise ValueError(
                        "NOTIFICATION_SMTP_USE_TLS must be true in staging/production"
                    )
                if self.notification_smtp_from_address.strip().lower().endswith(".local"):
                    raise ValueError(
                        "NOTIFICATION_SMTP_FROM_ADDRESS must not use a .local domain "
                        "in staging/production"
                    )
        if self.attachment_storage_provider == "s3":
            bucket = (self.attachment_s3_bucket or "").strip()
            if self.app_env in {"staging", "production"}:
                if not bucket:
                    raise ValueError(
                        "ATTACHMENT_S3_BUCKET must be configured when "
                        "ATTACHMENT_STORAGE_PROVIDER=s3"
                    )
                has_static_creds = bool(
                    (self.attachment_s3_access_key_id or "").strip()
                    and (self.attachment_s3_secret_access_key or "").strip()
                )
                if not has_static_creds and not self.attachment_s3_use_iam_role:
                    raise ValueError(
                        "S3 storage in staging/production requires static credentials or "
                        "ATTACHMENT_S3_USE_IAM_ROLE=true"
                    )
        return self

    def safe_diagnostics_summary(self) -> dict[str, Any]:
        """Return non-secret configuration posture for internal admin diagnostics."""
        return {
            "app_env": self.app_env,
            "database_configured": bool(self.database_url),
            "db_pool_size": self.db_pool_size,
            "db_max_overflow": self.db_max_overflow,
            "session_cookie_secure": self.session_cookie_secure,
            "session_cookie_samesite": self.session_cookie_samesite,
            "csrf_secret_configured": bool((self.auth_csrf_secret or "").strip()),
            "trust_proxy_headers": self.trust_proxy_headers,
            "attachment_storage_provider": self.attachment_storage_provider,
            "notification_email_enabled": self.notification_email_enabled,
            "notification_email_provider": self.notification_email_provider,
            "rate_limit_enabled": self.rate_limit_enabled,
            "docs_enabled": self.app_env != "production",
        }


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
