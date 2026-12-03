"""Service operations for granting and revoking explicit internal PSE tenant access."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.authorization.service import resolve_global_authorization
from app.core.domain_errors import (
    DomainValidationError,
    NotFoundError,
    RoleScopeViolationError,
)
from app.core.logging import get_correlation_id
from app.models.enums import (
    AccountType,
    AuthAuditOutcome,
    AuthEventType,
    OrganizationStatus,
    RoleKey,
)
from app.models.mixins import utc_now
from app.models.support_grant import OrganizationSupportGrant
from app.repositories.auth import AuthAuditRepository
from app.repositories.identity import UserRepository
from app.repositories.organization import OrganizationRepository
from app.repositories.support_access import SupportGrantRepository

_GRANTOR_ROLES: frozenset[RoleKey] = frozenset({RoleKey.PLATFORM_ADMIN, RoleKey.SUPPORT_MANAGER})
_GRANTEE_ROLES: frozenset[RoleKey] = frozenset(
    {RoleKey.PRODUCT_SUPPORT_ENGINEER, RoleKey.SUPPORT_MANAGER}
)


def _ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def grant_internal_support_access(
    session: Session,
    *,
    organization_id: uuid.UUID,
    target_user_id: uuid.UUID,
    granted_by_user_id: uuid.UUID,
    reason: str,
    expires_at: datetime,
) -> OrganizationSupportGrant:
    """Grant time-bounded, auditable access to one organization for an internal engineer.

    Self-grants and grants by unauthorized engineers are strictly rejected.
    """
    if target_user_id == granted_by_user_id:
        raise RoleScopeViolationError("Internal engineers cannot self-grant tenant access")

    cleaned_reason = " ".join(reason.strip().split())
    if not cleaned_reason:
        raise DomainValidationError("Support access reason must not be blank")

    now = utc_now()
    expires_utc = _ensure_utc(expires_at)
    if expires_utc <= now:
        raise DomainValidationError("Support access expiration must be in the future")

    user_repo = UserRepository(session)
    org_repo = OrganizationRepository(session)

    organization = org_repo.get_by_id(organization_id)
    if organization is None or organization.status != OrganizationStatus.ACTIVE.value:
        raise NotFoundError("Target active organization does not exist")

    grantor = user_repo.get_by_id(granted_by_user_id)
    if (
        grantor is None
        or not grantor.is_active
        or grantor.account_type != AccountType.INTERNAL.value
    ):
        raise RoleScopeViolationError("Grantor must be an active internal administrator/manager")

    grantor_roles, _ = resolve_global_authorization(session, user=grantor)
    if not any(role in _GRANTOR_ROLES for role in grantor_roles):
        raise RoleScopeViolationError("Grantor lacks authority to approve internal tenant access")

    target_user = user_repo.get_by_id(target_user_id)
    if (
        target_user is None
        or not target_user.is_active
        or target_user.account_type != AccountType.INTERNAL.value
    ):
        raise RoleScopeViolationError("Target user must be an active internal support account")

    target_roles, _ = resolve_global_authorization(session, user=target_user)
    if not any(role in _GRANTEE_ROLES for role in target_roles):
        raise RoleScopeViolationError("Target user lacks an internal support role")

    grant = SupportGrantRepository(session).create(
        organization_id=organization_id,
        user_id=target_user_id,
        granted_by_user_id=granted_by_user_id,
        reason=cleaned_reason[:256],
        expires_at=expires_utc,
    )
    AuthAuditRepository(session).record(
        event_type=AuthEventType.SUPPORT_ACCESS_GRANTED.value,
        outcome=AuthAuditOutcome.SUCCESS.value,
        user_id=target_user_id,
        correlation_id=get_correlation_id(),
        reason=f"org:{organization_id}",
    )
    session.flush()
    return grant


def revoke_internal_support_access(
    session: Session,
    *,
    grant_id: uuid.UUID,
    revoked_by_user_id: uuid.UUID,
) -> OrganizationSupportGrant:
    """Immediately revoke an internal support access grant and record audit event."""
    grant_repo = SupportGrantRepository(session)
    grant = grant_repo.get_by_id(grant_id)
    if grant is None:
        raise NotFoundError("Support access grant does not exist")

    actor = UserRepository(session).get_by_id(revoked_by_user_id)
    if actor is None or not actor.is_active or actor.account_type != AccountType.INTERNAL.value:
        raise RoleScopeViolationError("Revoking user must be an active internal account")

    actor_roles, _ = resolve_global_authorization(session, user=actor)
    if not any(role in _GRANTOR_ROLES for role in actor_roles) and actor.id != grant.user_id:
        raise RoleScopeViolationError("Actor lacks authority to revoke this support grant")

    grant_repo.revoke(grant, revoked_by_user_id=revoked_by_user_id, revoked_at=utc_now())
    AuthAuditRepository(session).record(
        event_type=AuthEventType.SUPPORT_ACCESS_REVOKED.value,
        outcome=AuthAuditOutcome.SUCCESS.value,
        user_id=grant.user_id,
        correlation_id=get_correlation_id(),
        reason=f"org:{grant.organization_id}",
    )
    session.flush()
    return grant
