"""Structured logging setup with correlation ID propagation and secret redaction."""

import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

_correlation_id_ctx: ContextVar[str | None] = ContextVar("correlation_id", default=None)

# 1. URLs with embedded user:password@host credentials (postgresql, http, redis, etc.)
_SECRET_URL_RE = re.compile(
    r"([a-zA-Z][a-zA-Z0-9+.\-]*://[^:/\s]+:)([^\s]+)(@[^\s/]+)"
)

# 2. Authorization / Bearer / Basic / Token schemes
_AUTH_HEADER_RE = re.compile(
    r"(\bAuthorization\s*[:=]\s*(?:Bearer|Basic|Token)\s+)([^\s,;\"']+)",
    re.IGNORECASE,
)
_BEARER_RE = re.compile(r"(\bBearer\s+)([A-Za-z0-9._\-+/=]+)", re.IGNORECASE)

# 3. Cookie and Set-Cookie headers
_COOKIE_HEADER_RE = re.compile(
    r"(\b(?:Set-Cookie|Cookie)\s*[:=]\s*)([^\r\n]+)",
    re.IGNORECASE,
)

# 4. Sensitive query parameters (?token=..., &api_key=..., &password=..., etc.)
_QUERY_SECRET_RE = re.compile(
    r"([?&](?:token|access_token|refresh_token|api_key|apikey|key|secret|password|passwd|pwd|"
    r"session|session_id|sig|signature)=)([^&\s\"']+)",
    re.IGNORECASE,
)

# 5. Key=value or JSON-style "key": "value" secrets and env vars
_KV_SECRET_RE = re.compile(
    r"((?:[\"']?\b(?:password|passwd|pwd|password_hash|secret|secret_key|session_secret|"
    r"auth_csrf_secret|api_key|apikey|x-api-key|x-csrf-token|csrf_token|access_token|"
    r"refresh_token|auth_token|token_hash|private_key|database_url)\b[\"']?)"
    r"\s*[:=]\s*[\"']?)([^\"'\s,;}\]&]+)",
    re.IGNORECASE,
)


def set_correlation_id(correlation_id: str | None) -> None:
    """Bind the current request correlation ID to the execution context."""
    _correlation_id_ctx.set(correlation_id)


def get_correlation_id() -> str | None:
    """Retrieve the correlation ID for the current execution context."""
    return _correlation_id_ctx.get()


def redact_sensitive_text(message: str) -> str:
    """Mask credentials, tokens, cookies, API keys, and sensitive query params in logs."""
    masked = _SECRET_URL_RE.sub(r"\1***\3", message)
    masked = _AUTH_HEADER_RE.sub(r"\1***", masked)
    masked = _BEARER_RE.sub(r"\1***", masked)
    masked = _COOKIE_HEADER_RE.sub(r"\1***", masked)
    masked = _QUERY_SECRET_RE.sub(r"\1***", masked)
    masked = _KV_SECRET_RE.sub(r"\1***", masked)
    return masked


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON without leaking credentials."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_sensitive_text(record.getMessage()),
        }
        correlation_id = get_correlation_id()
        if correlation_id:
            payload["correlation_id"] = correlation_id

        for attr in ("method", "path", "status_code", "duration_ms"):
            value = getattr(record, attr, None)
            if value is not None:
                payload[attr] = value

        if record.exc_info:
            # Log exception type cleanly; avoid raw credential leakage in messages.
            exc_type = record.exc_info[0].__name__ if record.exc_info[0] else "Exception"
            payload["exception_type"] = exc_type

        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configure root and uvicorn loggers to emit structured JSON logs."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(StructuredJsonFormatter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(level.upper())

    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uv_logger = logging.getLogger(logger_name)
        uv_logger.handlers.clear()
        uv_logger.addHandler(handler)
        uv_logger.propagate = False
        uv_logger.setLevel(level.upper())
