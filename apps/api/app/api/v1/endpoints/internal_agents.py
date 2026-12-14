"""Internal support engineer/administrator endpoints for diagnostic agent registry."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.dependencies import (
    extract_client_ip,
    get_app_settings,
    get_db,
    require_csrf_for_session,
)
from app.authorization.dependencies import require_authenticated_user
from app.authorization.service import build_authorization_subject, record_authorization_denial
from app.core.config import Settings
from app.core.domain_errors import ConflictError, NotFoundError, RoleScopeViolationError
from app.models.enums import AccountType
from app.schemas.agent import (
    AgentDeviceRead,
    AgentEnrollmentCodeCreateRequest,
    AgentEnrollmentCodeCreateResponse,
    AgentEnrollmentCodeRead,
    AgentEnrollmentCodeRevokeResponse,
    AgentInstallerMetadataRead,
    AgentRevokeResponse,
)
from app.security.rate_limit import rate_limit_by_ip
from app.security.tokens import hash_client_ip
from app.services.agent import (
    create_agent_enrollment_code,
    get_agent_device,
    list_agent_devices,
    list_agent_enrollment_codes,
    resolve_verified_agent_installer,
    revoke_agent_device,
    revoke_agent_enrollment_code,
)
from app.services.auth import AuthContext

router = APIRouter(prefix="/internal/agents", tags=["Internal Diagnostic Agents"])

_AGENT_MANAGE_PERMISSIONS = ("support.diagnostics.execute", "platform.users.manage")


def _require_internal_agent_access(
    *,
    request: Request,
    auth_context: AuthContext,
    db: Session,
    settings: Settings,
) -> None:
    if auth_context.user.account_type != AccountType.INTERNAL.value:
        ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
        record_authorization_denial(
            db,
            user_id=auth_context.user.id,
            session_id=auth_context.session.id,
            reason="internal_agent_registry_requires_internal_account",
            client_ip_hash=ip_hash,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )

    subject = build_authorization_subject(db, user=auth_context.user)
    if not any(p in subject.global_permissions for p in _AGENT_MANAGE_PERMISSIONS):
        ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
        record_authorization_denial(
            db,
            user_id=auth_context.user.id,
            session_id=auth_context.session.id,
            reason="missing_agent_registry_permission",
            client_ip_hash=ip_hash,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )


@router.post(
    "/enrollment-codes",
    response_model=AgentEnrollmentCodeCreateResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(require_csrf_for_session),
        Depends(
            rate_limit_by_ip(
                route_group="agent_enrollment_code_create",
                limit_getter=lambda s: (
                    s.rate_limit_agent_enroll_requests,
                    s.rate_limit_agent_enroll_window_seconds,
                ),
            )
        ),
    ],
    summary="Generate a single-use, short-lived diagnostic agent pairing code",
)
def post_enrollment_code(
    payload: AgentEnrollmentCodeCreateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AgentEnrollmentCodeCreateResponse:
    """Issue a one-time pairing code for an authorized internal engineer."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_agent_access(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        return create_agent_enrollment_code(db, actor=auth_context.user, payload=payload)
    except RoleScopeViolationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc


@router.get(
    "/enrollment-codes",
    response_model=list[AgentEnrollmentCodeRead],
    status_code=status.HTTP_200_OK,
    summary="List recent diagnostic agent pairing codes and their non-secret status",
)
def get_enrollment_codes(
    request: Request,
    response: Response,
    limit: int = Query(default=50, ge=1, le=200),
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[AgentEnrollmentCodeRead]:
    """List pending, used, expired, or revoked pairing codes for the internal user."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_agent_access(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    return list_agent_enrollment_codes(db, actor=auth_context.user, limit=limit)


@router.post(
    "/enrollment-codes/{code_id}/revoke",
    response_model=AgentEnrollmentCodeRevokeResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Revoke an unused diagnostic agent pairing code",
)
def post_revoke_enrollment_code(
    code_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AgentEnrollmentCodeRevokeResponse:
    """Revoke a pending pairing code prior to redemption."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_agent_access(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        return revoke_agent_enrollment_code(db, actor=auth_context.user, code_id=code_id)
    except RoleScopeViolationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        ) from exc
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.get(
    "/installer/metadata",
    response_model=AgentInstallerMetadataRead,
    status_code=status.HTTP_200_OK,
    summary="Inspect optional verified Windows agent installer metadata and checksum",
)
def get_agent_installer_metadata(
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AgentInstallerMetadataRead:
    """Return installer filename, version, size, and verified SHA-256 when hosted."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_agent_access(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    metadata, _ = resolve_verified_agent_installer(settings)
    return metadata


@router.get(
    "/installer/download",
    status_code=status.HTTP_200_OK,
    summary="Download verified Windows diagnostic agent installer when configured",
)
def download_agent_installer(
    request: Request,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> FileResponse:
    """Serve the operator-configured Windows agent installer binary with safe download headers."""
    _require_internal_agent_access(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    metadata, installer_path = resolve_verified_agent_installer(settings)
    if not metadata.available or installer_path is None or metadata.filename is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=metadata.reason or "Windows agent installer is unavailable.",
        )
    return FileResponse(
        path=installer_path,
        media_type="application/vnd.microsoft.portable-executable",
        filename=metadata.filename,
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "",
    response_model=list[AgentDeviceRead],
    status_code=status.HTTP_200_OK,
    summary="List enrolled internal diagnostic agent devices",
)
def get_agent_devices(
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[AgentDeviceRead]:
    """List enrolled diagnostic devices visible to the internal engineer or admin."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_agent_access(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    return list_agent_devices(db, actor=auth_context.user)


@router.get(
    "/{device_id}",
    response_model=AgentDeviceRead,
    status_code=status.HTTP_200_OK,
    summary="Get a single enrolled diagnostic agent device",
)
def get_agent_device_detail(
    device_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AgentDeviceRead:
    """Fetch a single diagnostic device if owned or authorized."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_agent_access(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        return get_agent_device(db, actor=auth_context.user, device_id=device_id)
    except RoleScopeViolationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        ) from exc
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.post(
    "/{device_id}/revoke",
    response_model=AgentRevokeResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Immediately revoke an enrolled diagnostic agent device",
)
def post_revoke_agent_device(
    device_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AgentRevokeResponse:
    """Revoke device credentials immediately and record an audit event."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_agent_access(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        return revoke_agent_device(db, actor=auth_context.user, device_id=device_id)
    except RoleScopeViolationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        ) from exc
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
