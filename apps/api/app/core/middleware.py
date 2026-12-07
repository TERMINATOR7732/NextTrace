"""HTTP middleware for correlation IDs, structured request logging, and baseline headers."""

import logging
import re
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging import set_correlation_id

logger = logging.getLogger(__name__)

CORRELATION_HEADER = "X-Correlation-ID"
_SAFE_CORRELATION_RE = re.compile(r"^[A-Za-z0-9._\-]{8,64}$")


def _resolve_correlation_id(raw_value: str | None) -> str:
    if raw_value and _SAFE_CORRELATION_RE.match(raw_value.strip()):
        return raw_value.strip()
    return str(uuid.uuid4())


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attaches a correlation ID to each request and logs request completion safely."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        correlation_id = _resolve_correlation_id(request.headers.get(CORRELATION_HEADER))
        request.state.correlation_id = correlation_id
        set_correlation_id(correlation_id)
        started_at = time.perf_counter()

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

        response.headers[CORRELATION_HEADER] = correlation_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response
