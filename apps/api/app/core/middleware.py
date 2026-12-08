"""HTTP middleware for correlation IDs, security headers, body limits, and request logging."""

import logging
import re
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from app.core.config import Settings, get_settings
from app.core.logging import set_correlation_id
from app.schemas.common import ApiErrorDetail, ApiErrorResponse

logger = logging.getLogger(__name__)

CORRELATION_HEADER = "X-Correlation-ID"
_SAFE_CORRELATION_RE = re.compile(r"^[A-Za-z0-9._\-]{8,64}$")
_SENSITIVE_CACHE_PREFIXES = ("/api/v1/auth", "/api/v1/notifications", "/api/v1/internal")


def _resolve_correlation_id(raw_value: str | None) -> str:
    if raw_value and _SAFE_CORRELATION_RE.match(raw_value.strip()):
        return raw_value.strip()
    return str(uuid.uuid4())


def _is_https_request(request: Request, settings: Settings) -> bool:
    if request.url.scheme.lower() == "https":
        return True
    if settings.trust_proxy_headers:
        proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
        return proto == "https"
    return False


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attaches correlation IDs, enforces body limits, and applies production security headers."""

    def __init__(self, app: ASGIApp, settings: Settings | None = None) -> None:
        super().__init__(app)
        self._settings = settings

    def _active_settings(self, request: Request) -> Settings:
        if self._settings is not None:
            return self._settings
        app_settings = getattr(request.app.state, "settings", None)
        if isinstance(app_settings, Settings):
            return app_settings
        return get_settings()

    def _apply_security_headers(
        self,
        request: Request,
        response: Response,
        settings: Settings,
        correlation_id: str,
    ) -> None:
        response.headers[CORRELATION_HEADER] = correlation_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
        )
        response.headers.setdefault("Content-Security-Policy", settings.csp_policy)

        if (
            settings.app_env in {"staging", "production"}
            and settings.hsts_max_age_seconds > 0
            and _is_https_request(request, settings)
        ):
            response.headers.setdefault(
                "Strict-Transport-Security",
                f"max-age={settings.hsts_max_age_seconds}; includeSubDomains",
            )

        if any(request.url.path.startswith(prefix) for prefix in _SENSITIVE_CACHE_PREFIXES):
            response.headers.setdefault("Cache-Control", "no-store")
            response.headers.setdefault("Pragma", "no-cache")

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        settings = self._active_settings(request)
        correlation_id = _resolve_correlation_id(request.headers.get(CORRELATION_HEADER))
        request.state.correlation_id = correlation_id
        set_correlation_id(correlation_id)
        started_at = time.perf_counter()

        raw_content_length = request.headers.get("content-length")
        if raw_content_length is not None:
            try:
                content_length = int(raw_content_length)
            except ValueError:
                content_length = -1
            if content_length < 0 or content_length > settings.max_request_body_bytes:
                status_code = 413 if content_length > settings.max_request_body_bytes else 400
                code = "PAYLOAD_TOO_LARGE" if status_code == 413 else "INVALID_CONTENT_LENGTH"
                message = (
                    "Request payload exceeds maximum allowed size"
                    if status_code == 413
                    else "Invalid Content-Length header"
                )
                error_resp = JSONResponse(
                    status_code=status_code,
                    content=ApiErrorResponse(
                        error=ApiErrorDetail(
                            code=code,
                            message=message,
                            correlation_id=correlation_id,
                        )
                    ).model_dump(),
                )
                self._apply_security_headers(request, error_resp, settings, correlation_id)
                set_correlation_id(None)
                return error_resp

        response: Response | None = None
        try:
            response = await call_next(request)
        finally:
            duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
            status_code = response.status_code if response is not None else 500
            logger.info(
                "HTTP request processed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )
            set_correlation_id(None)

        self._apply_security_headers(request, response, settings, correlation_id)
        return response
