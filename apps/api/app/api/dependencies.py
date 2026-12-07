"""FastAPI dependency injection providers."""

from collections.abc import Generator

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db_session
from app.security.csrf import enforce_session_csrf
from app.services.auth import AuthContext, AuthenticationError, validate_session_token


def get_app_settings(request: Request) -> Settings:
    """Provide application settings for route handlers and services."""
    app_settings = getattr(request.app.state, "settings", None)
    if isinstance(app_settings, Settings):
        return app_settings
    return get_settings()


def get_db() -> Generator[Session, None, None]:
    """Provide a transactional SQLAlchemy session dependency."""
    yield from get_db_session()


def extract_client_ip(request: Request, settings: Settings) -> str | None:
    """Resolve client IP without trusting arbitrary proxy headers unless explicitly configured."""
    if settings.trust_proxy_headers:
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            rightmost = forwarded_for.split(",")[-1].strip()
            if rightmost:
                return rightmost
    return request.client.host if request.client else None


def get_current_auth_context(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AuthContext:
    """Authenticate the current request from its HttpOnly session cookie."""
    raw_token = request.cookies.get(settings.session_cookie_name)
    client_ip = extract_client_ip(request, settings)
    try:
        return validate_session_token(
            db,
            raw_token=raw_token,
            settings=settings,
            client_ip=client_ip,
        )
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=exc.message,
        ) from exc


def require_csrf_for_session(
    request: Request,
    auth_context: AuthContext = Depends(get_current_auth_context),
    settings: Settings = Depends(get_app_settings),
) -> AuthContext:
    """Enforce session-bound CSRF and Origin validation for state-changing endpoints."""
    enforce_session_csrf(
        request,
        session_id=auth_context.session.id,
        csrf_nonce=auth_context.session.csrf_nonce,
        settings=settings,
    )
    return auth_context
