"""Reusable FastAPI dependencies for RBAC and organization-scoped authorization."""

import uuid
from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies import (
    extract_client_ip,
    get_app_settings,
    get_current_auth_context,
    get_db,
)
from app.authorization.constants import PermissionMatchMode
from app.authorization.models import AuthorizationSubject
from app.authorization.policies import (
    evaluate_global_role_policy,
    evaluate_organization_membership_policy,
    evaluate_permission_policy,
)
from app.authorization.service import build_authorization_subject, record_authorization_denial
from app.core.config import Settings
from app.models.enums import RoleKey
from app.security.tokens import hash_client_ip
from app.services.auth import AuthContext


def require_authenticated_user(
    auth_context: AuthContext = Depends(get_current_auth_context),
) -> AuthContext:
    """Require an active authenticated session and active user account (401 otherwise)."""
    return auth_context


def _parse_organization_uuid(raw_org_id: str | None) -> uuid.UUID:
    if not raw_org_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )
    try:
        return uuid.UUID(str(raw_org_id))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid organization identifier",
        ) from exc


def _deny_with_audit(
    db: Session,
    *,
    request: Request,
    auth_context: AuthContext,
    settings: Settings,
    reason: str,
) -> HTTPException:
    ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
    record_authorization_denial(
        db,
        user_id=auth_context.user.id,
        session_id=auth_context.session.id,
        reason=reason,
        client_ip_hash=ip_hash,
    )
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Insufficient permissions",
    )


def require_global_role(
    *roles: RoleKey,
    match: PermissionMatchMode = PermissionMatchMode.ANY,
) -> Callable[..., AuthorizationSubject]:
    """Dependency factory enforcing one or more global internal roles."""

    def _dependency(
        request: Request,
        auth_context: AuthContext = Depends(require_authenticated_user),
        db: Session = Depends(get_db),
        settings: Settings = Depends(get_app_settings),
    ) -> AuthorizationSubject:
        subject = build_authorization_subject(db, user=auth_context.user)
        if not evaluate_global_role_policy(subject, roles, match=match):
            raise _deny_with_audit(
                db,
                request=request,
                auth_context=auth_context,
                settings=settings,
                reason=f"missing_global_role:{match.value}",
            )
        return subject

    return _dependency


def require_organization_membership(
    org_id_param: str = "organization_id",
) -> Callable[..., AuthorizationSubject]:
    """Dependency factory enforcing active membership in the path-selected organization."""

    def _dependency(
        request: Request,
        auth_context: AuthContext = Depends(require_authenticated_user),
        db: Session = Depends(get_db),
        settings: Settings = Depends(get_app_settings),
    ) -> AuthorizationSubject:
        raw_org_id = request.path_params.get(org_id_param)
        organization_id = _parse_organization_uuid(
            str(raw_org_id) if raw_org_id is not None else None
        )
        subject = build_authorization_subject(
            db,
            user=auth_context.user,
            organization_id=organization_id,
        )
        if not evaluate_organization_membership_policy(subject, organization_id):
            raise _deny_with_audit(
                db,
                request=request,
                auth_context=auth_context,
                settings=settings,
                reason="missing_or_inactive_organization_membership",
            )
        return subject

    return _dependency


def require_permission(
    *permissions: str,
    organization_scoped: bool = False,
    org_id_param: str = "organization_id",
    match: PermissionMatchMode = PermissionMatchMode.ALL,
) -> Callable[..., AuthorizationSubject]:
    """Dependency factory enforcing global or organization-scoped permission(s)."""

    def _dependency(
        request: Request,
        auth_context: AuthContext = Depends(require_authenticated_user),
        db: Session = Depends(get_db),
        settings: Settings = Depends(get_app_settings),
    ) -> AuthorizationSubject:
        organization_id: uuid.UUID | None = None
        if organization_scoped:
            raw_org_id = request.path_params.get(org_id_param)
            organization_id = _parse_organization_uuid(
                str(raw_org_id) if raw_org_id is not None else None
            )

        subject = build_authorization_subject(
            db,
            user=auth_context.user,
            organization_id=organization_id,
        )
        if not evaluate_permission_policy(
            subject,
            permissions,
            organization_id=organization_id,
            match=match,
        ):
            scope_label = "org" if organization_scoped else "global"
            raise _deny_with_audit(
                db,
                request=request,
                auth_context=auth_context,
                settings=settings,
                reason=f"missing_{scope_label}_permission:{match.value}",
            )
        return subject

    return _dependency
