"""Authoritative database permission resolution and authorization denial auditing."""

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.authorization.models import AuthorizationSubject, OrganizationAuthorizationContext
from app.core.logging import get_correlation_id
from app.models.enums import (
    AccountType,
    AuthAuditOutcome,
    AuthEventType,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
    RoleScope,
)
from app.models.membership import OrganizationMembership
from app.models.organization import Organization
from app.models.permission import Permission
from app.models.role import Role, RolePermission, UserGlobalRole
from app.models.user import User
from app.repositories.auth import AuthAuditRepository

logger = logging.getLogger(__name__)


def resolve_global_authorization(
    session: Session,
    *,
    user: User,
) -> tuple[frozenset[RoleKey], frozenset[str]]:
    """Resolve global internal roles and their permissions from authoritative DB records."""
    if not user.is_active or user.account_type != AccountType.INTERNAL.value:
        return frozenset(), frozenset()

    role_stmt = (
        select(Role)
        .join(UserGlobalRole, UserGlobalRole.role_id == Role.id)
        .where(
            UserGlobalRole.user_id == user.id,
            Role.scope == RoleScope.GLOBAL_INTERNAL.value,
        )
    )
    roles = list(session.scalars(role_stmt).all())
    if not roles:
        return frozenset(), frozenset()

    role_ids = [role.id for role in roles]
    role_keys = frozenset(RoleKey(role.key) for role in roles)

    perm_stmt = (
        select(Permission.key)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id.in_(role_ids))
    )
    perm_keys = frozenset(session.scalars(perm_stmt).all())
    return role_keys, perm_keys


def resolve_organization_authorization(
    session: Session,
    *,
    user: User,
    organization_id: uuid.UUID,
) -> OrganizationAuthorizationContext | None:
    """Resolve active organization membership, role, and permissions for a customer user."""
    if not user.is_active or user.account_type != AccountType.CUSTOMER.value:
        return None

    stmt = (
        select(OrganizationMembership, Role)
        .join(Organization, Organization.id == OrganizationMembership.organization_id)
        .join(Role, Role.id == OrganizationMembership.role_id)
        .where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.status == MembershipStatus.ACTIVE.value,
            Organization.status == OrganizationStatus.ACTIVE.value,
            Role.scope == RoleScope.ORGANIZATION.value,
        )
    )
    row = session.execute(stmt).first()
    if row is None:
        return None

    membership, role = row
    perm_stmt = (
        select(Permission.key)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role.id)
    )
    perm_keys = frozenset(session.scalars(perm_stmt).all())

    return OrganizationAuthorizationContext(
        organization_id=organization_id,
        membership_id=membership.id,
        role_key=RoleKey(role.key),
        permissions=perm_keys,
    )


def build_authorization_subject(
    session: Session,
    *,
    user: User,
    organization_id: uuid.UUID | None = None,
) -> AuthorizationSubject:
    """Construct an authoritative AuthorizationSubject for the current request."""
    global_roles, global_permissions = resolve_global_authorization(session, user=user)
    org_context = (
        resolve_organization_authorization(session, user=user, organization_id=organization_id)
        if organization_id is not None
        else None
    )
    return AuthorizationSubject(
        user_id=user.id,
        account_type=AccountType(user.account_type),
        global_roles=global_roles,
        global_permissions=global_permissions,
        organization_context=org_context,
    )


def record_authorization_denial(
    session: Session,
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID | None,
    reason: str,
    client_ip_hash: str | None = None,
) -> None:
    """Persist an authorization denial audit event without ever granting access on error."""
    try:
        AuthAuditRepository(session).record(
            event_type=AuthEventType.AUTHZ_DENIED.value,
            outcome=AuthAuditOutcome.FAILURE.value,
            user_id=user_id,
            session_id=session_id,
            correlation_id=get_correlation_id(),
            reason=reason[:128],
            client_ip_hash=client_ip_hash,
        )
        session.commit()
    except Exception as exc:
        logger.warning("Failed to persist authorization denial audit event: %s", type(exc).__name__)
        try:
            session.rollback()
        except Exception as rb_exc:
            logger.debug("Audit rollback failed: %s", type(rb_exc).__name__)
