"""Authoritative TenantContext resolution for customer memberships and internal support grants."""

import uuid

from sqlalchemy.orm import Session

from app.authorization.service import (
    resolve_global_authorization,
    resolve_organization_authorization,
)
from app.models.enums import AccountType, OrganizationStatus, RoleKey
from app.models.mixins import utc_now
from app.models.organization import Organization
from app.models.user import User
from app.repositories.support_access import SupportGrantRepository
from app.tenancy.models import TenantAccessKind, TenantContext

_SUPPORT_ROLES_ORDER: tuple[RoleKey, ...] = (
    RoleKey.SUPPORT_MANAGER,
    RoleKey.PRODUCT_SUPPORT_ENGINEER,
)


def resolve_tenant_context(
    session: Session,
    *,
    user: User,
    organization_id: uuid.UUID,
) -> TenantContext | None:
    """Resolve an authoritative TenantContext or return None (deny by default).

    - Customer accounts require an active Organization, active OrganizationMembership,
      and organization-scoped role.
    - Internal accounts require an active Organization, an internal support global role,
      AND an active, non-expired, non-revoked OrganizationSupportGrant for this tenant.
      Global roles alone NEVER grant unrestricted access to customer tenants.
    """
    if not user.is_active:
        return None

    if user.account_type == AccountType.CUSTOMER.value:
        org_auth = resolve_organization_authorization(
            session,
            user=user,
            organization_id=organization_id,
        )
        if org_auth is None:
            return None
        return TenantContext(
            organization_id=org_auth.organization_id,
            actor_user_id=user.id,
            actor_account_type=AccountType.CUSTOMER,
            access_kind=TenantAccessKind.CUSTOMER_MEMBERSHIP,
            effective_role_key=org_auth.role_key,
            permissions=org_auth.permissions,
            membership_id=org_auth.membership_id,
        )

    if user.account_type == AccountType.INTERNAL.value:
        organization = session.get(Organization, organization_id)
        if organization is None or organization.status != OrganizationStatus.ACTIVE.value:
            return None

        global_roles, global_permissions = resolve_global_authorization(session, user=user)
        effective_support_role = next(
            (role for role in _SUPPORT_ROLES_ORDER if role in global_roles),
            None,
        )
        if effective_support_role is None:
            return None

        grant = SupportGrantRepository(session).get_active_grant(
            organization_id=organization_id,
            user_id=user.id,
            now=utc_now(),
        )
        if grant is None:
            return None

        return TenantContext(
            organization_id=organization_id,
            actor_user_id=user.id,
            actor_account_type=AccountType.INTERNAL,
            access_kind=TenantAccessKind.INTERNAL_SUPPORT_GRANT,
            effective_role_key=effective_support_role,
            permissions=global_permissions,
            support_grant_id=grant.id,
        )

    return None
