"""Origin/Referer validation and session-bound CSRF enforcement."""

from urllib.parse import urlparse

from fastapi import HTTPException, Request, status

from app.core.config import Settings
from app.security.tokens import verify_csrf_token


def _extract_origin(raw_url: str) -> str | None:
    cleaned = raw_url.strip()
    if not cleaned or cleaned.lower() == "null":
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def _is_trusted_origin(candidate_origin: str, request: Request, settings: Settings) -> bool:
    allowed = {origin.lower() for origin in settings.allowed_cors_origins if origin != "*"}
    request_origin = f"{request.url.scheme.lower()}://{request.url.netloc.lower()}"
    allowed.add(request_origin)
    return candidate_origin in allowed


def validate_request_origin(request: Request, settings: Settings) -> None:
    """Reject state-changing requests carrying an untrusted Origin or Referer header."""
    raw_origin = request.headers.get("origin")
    if raw_origin is not None:
        origin = _extract_origin(raw_origin)
        if origin is None or not _is_trusted_origin(origin, request, settings):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Untrusted request origin",
            )
        return

    raw_referer = request.headers.get("referer")
    if raw_referer is not None:
        referer_origin = _extract_origin(raw_referer)
        if referer_origin is None or not _is_trusted_origin(referer_origin, request, settings):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Untrusted request referer",
            )


def enforce_session_csrf(
    request: Request,
    *,
    session_id: object,
    csrf_nonce: str,
    settings: Settings,
) -> None:
    """Validate both Origin/Referer and the session-bound CSRF header token."""
    import uuid

    validate_request_origin(request, settings)

    if not isinstance(session_id, uuid.UUID):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed",
        )

    provided_token = request.headers.get(settings.csrf_header_name)
    if not verify_csrf_token(provided_token, session_id, csrf_nonce, settings):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token",
        )
