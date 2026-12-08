"""Authentication endpoints: login, logout, current user, and session-bound CSRF."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import (
    extract_client_ip,
    get_app_settings,
    get_current_auth_context,
    get_db,
    require_csrf_for_session,
)
from app.core.config import Settings
from app.schemas.auth import (
    AuthenticatedUserResponse,
    CsrfTokenResponse,
    LoginRequest,
    LogoutResponse,
)
from app.security.csrf import validate_request_origin
from app.security.rate_limit import rate_limit_by_ip
from app.security.tokens import compute_csrf_token
from app.services.auth import (
    AuthContext,
    AuthenticationError,
    LoginThrottledError,
    authenticate_with_password,
    get_user_internal_auth_context,
    get_user_organization_summaries,
    logout_session,
    to_authenticated_user_response,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/login",
    response_model=AuthenticatedUserResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(
            rate_limit_by_ip(
                route_group="auth_login",
                limit_getter=lambda s: (
                    s.rate_limit_auth_requests,
                    s.rate_limit_auth_window_seconds,
                ),
            )
        )
    ],
    summary="Authenticate user and issue server-managed session cookie",
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AuthenticatedUserResponse:
    """Verify email and Argon2id password, rotate session, and set HttpOnly cookie."""
    validate_request_origin(request, settings)
    client_ip = extract_client_ip(request, settings)
    prior_token = request.cookies.get(settings.session_cookie_name)

    try:
        result = authenticate_with_password(
            db,
            normalized_email=payload.email,
            plain_password=payload.password,
            settings=settings,
            client_ip=client_ip,
            user_agent=request.headers.get("user-agent"),
            prior_raw_session_token=prior_token,
        )
    except LoginThrottledError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=exc.message,
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=exc.message,
        ) from exc

    response.set_cookie(
        key=settings.session_cookie_name,
        value=result.raw_session_token,
        max_age=settings.session_absolute_timeout_seconds,
        path=settings.session_cookie_path,
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite=settings.session_cookie_samesite,
    )
    response.headers["Cache-Control"] = "no-store"
    return result.user


@router.post(
    "/logout",
    response_model=LogoutResponse,
    status_code=status.HTTP_200_OK,
    summary="Revoke current session and clear cookie",
)
def logout(
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_csrf_for_session),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> LogoutResponse:
    """Revoke active server session and delete browser session cookie."""
    client_ip = extract_client_ip(request, settings)
    logout_session(
        db,
        auth_context=auth_context,
        settings=settings,
        client_ip=client_ip,
    )
    response.delete_cookie(
        key=settings.session_cookie_name,
        path=settings.session_cookie_path,
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite=settings.session_cookie_samesite,
    )
    response.headers["Cache-Control"] = "no-store"
    return LogoutResponse(status="logged_out")


@router.get(
    "/me",
    response_model=AuthenticatedUserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current authenticated user",
)
def read_current_user(
    response: Response,
    auth_context: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> AuthenticatedUserResponse:
    """Return minimal authenticated user details from server-validated session."""
    response.headers["Cache-Control"] = "no-store"
    organizations = get_user_organization_summaries(db, auth_context.user)
    global_roles, permissions, support_orgs = get_user_internal_auth_context(db, auth_context.user)
    return to_authenticated_user_response(
        auth_context.user,
        organizations=organizations,
        global_roles=global_roles,
        permissions=permissions,
        support_organizations=support_orgs,
    )


@router.get(
    "/csrf",
    response_model=CsrfTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Obtain session-bound CSRF token",
)
def get_csrf_token(
    response: Response,
    auth_context: AuthContext = Depends(get_current_auth_context),
    settings: Settings = Depends(get_app_settings),
) -> CsrfTokenResponse:
    """Return HMAC-derived CSRF token bound to the authenticated session."""
    token = compute_csrf_token(
        auth_context.session.id,
        auth_context.session.csrf_nonce,
        settings,
    )
    response.headers["Cache-Control"] = "no-store"
    return CsrfTokenResponse(
        csrf_token=token,
        header_name=settings.csrf_header_name,
    )
