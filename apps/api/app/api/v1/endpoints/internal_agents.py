"""Internal support engineer/administrator endpoints for diagnostic agent registry."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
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
from app.core.domain_errors import NotFoundError, RoleScopeViolationError
from app.models.enums import AccountType
from app.schemas.agent import (
    AgentDeviceRead,
    AgentEnrollmentCodeCreateRequest,
    AgentEnrollmentCodeCreateResponse,
    AgentRevokeResponse,
)
from app.security.tokens import hash_client_ip
from app.services.agent import (
    create_agent_enrollment_code,
    get_agent_device,
    list_agent_devices,
    revoke_agent_device,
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
    dependencies=[Depends(require_csrf_for_session)],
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
