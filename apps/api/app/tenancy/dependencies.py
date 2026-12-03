"""FastAPI dependencies enforcing verified TenantContext and transaction-local RLS binding."""

import uuid
from collections.abc import AsyncIterator, Callable

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies import extract_client_ip, get_app_settings, get_db
from app.authorization.constants import KNOWN_PERMISSION_KEYS, PermissionMatchMode
from app.authorization.dependencies import require_authenticated_user
from app.authorization.service import record_authorization_denial
from app.core.config import Settings
from app.security.tokens import hash_client_ip
from app.services.auth import AuthContext
from app.tenancy.context import (
    bind_tenant_context,
    clear_postgres_tenant_context,
    set_postgres_tenant_context,
)
from app.tenancy.models import TenantContext
from app.tenancy.service import resolve_tenant_context


def _parse_tenant_uuid(raw_org_id: str | None) -> uuid.UUID:
    if not raw_org_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )
    try:
        return uuid.UUID(str(raw_org_id))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid organization identifier",
        ) from exc


def require_tenant_context(
    org_id_param: str = "organization_id",
) -> Callable[..., AsyncIterator[TenantContext]]:
    """Dependency factory resolving and binding a request-scoped TenantContext."""

    async def _dependency(
        request: Request,
        auth_context: AuthContext = Depends(require_authenticated_user),
        db: Session = Depends(get_db),
        settings: Settings = Depends(get_app_settings),
    ) -> AsyncIterator[TenantContext]:
        raw_org_id = request.path_params.get(org_id_param)
        organization_id = _parse_tenant_uuid(
            str(raw_org_id) if raw_org_id is not None else None
        )

        # Bind transaction-local PostgreSQL RLS context before tenant-table queries.
        set_postgres_tenant_context(
            db,
            organization_id=organization_id,
            actor_user_id=auth_context.user.id,
        )
        tenant_ctx = resolve_tenant_context(
            db,
            user=auth_context.user,
            organization_id=organization_id,
        )
        if tenant_ctx is None:
            clear_postgres_tenant_context(db)
            ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
            record_authorization_denial(
                db,
                user_id=auth_context.user.id,
                session_id=auth_context.session.id,
                reason="tenant_access_denied",
                client_ip_hash=ip_hash,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )

        bind_tenant_context(tenant_ctx)
        try:
            yield tenant_ctx
        finally:
            bind_tenant_context(None)

    return _dependency


def require_tenant_permission(
    *permissions: str,
    org_id_param: str = "organization_id",
    match: PermissionMatchMode = PermissionMatchMode.ALL,
) -> Callable[..., TenantContext]:
    """Dependency factory enforcing both verified TenantContext and specific permission(s)."""
    tenant_dep = require_tenant_context(org_id_param=org_id_param)

    def _dependency(
        request: Request,
        tenant_ctx: TenantContext = Depends(tenant_dep),
        auth_context: AuthContext = Depends(require_authenticated_user),
        db: Session = Depends(get_db),
        settings: Settings = Depends(get_app_settings),
    ) -> TenantContext:
        valid_keys = bool(permissions) and all(
            p != "*" and p in KNOWN_PERMISSION_KEYS for p in permissions
        )
        allowed = False
        if valid_keys:
            if match == PermissionMatchMode.ALL:
                allowed = all(p in tenant_ctx.permissions for p in permissions)
            elif match == PermissionMatchMode.ANY:
                allowed = any(p in tenant_ctx.permissions for p in permissions)

        if not allowed:
            ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
            record_authorization_denial(
                db,
                user_id=auth_context.user.id,
                session_id=auth_context.session.id,
                reason=f"missing_tenant_permission:{match.value}",
                client_ip_hash=ip_hash,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return tenant_ctx

    return _dependency
