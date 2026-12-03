"""Centralized normalization and invariant validation for identity, orgs, and roles."""

import re

from app.core.domain_errors import DomainValidationError, RoleScopeViolationError
from app.models.enums import (
    AccountStatus,
    AccountType,
    MembershipStatus,
    OrganizationStatus,
    RoleScope,
)
from app.models.membership import OrganizationMembership
from app.models.organization import Organization
from app.models.role import Role
from app.models.user import User

_EMAIL_RE = re.compile(
    r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
)
_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def normalize_and_validate_email(raw_email: str) -> str:
    """Trim, lowercase, and validate email format without persisting raw case variants."""
    normalized = raw_email.strip().lower()
    if not normalized or len(normalized) > 320 or ".." in normalized:
        raise DomainValidationError("Invalid email address format")
    if not _EMAIL_RE.match(normalized):
        raise DomainValidationError("Invalid email address format")
    return normalized


def normalize_and_validate_slug(raw_slug: str) -> str:
    """Trim, lowercase, and validate organization slug format."""
    normalized = raw_slug.strip().lower()
    if len(normalized) < 2 or len(normalized) > 80 or not _SLUG_RE.match(normalized):
        raise DomainValidationError(
            "Organization slug must be 2-80 lowercase alphanumeric characters with single hyphens"
        )
    return normalized


def validate_display_name(raw_name: str, *, field_label: str = "Display name") -> str:
    """Normalize and validate non-empty display names."""
    cleaned = " ".join(raw_name.strip().split())
    if not cleaned:
        raise DomainValidationError(f"{field_label} must not be blank")
    return cleaned


def validate_global_role_assignment(user: User, role: Role) -> None:
    """Enforce that only internal users receive global_internal roles."""
    if user.account_type != AccountType.INTERNAL.value:
        raise RoleScopeViolationError(
            "Global internal roles cannot be assigned to customer accounts"
        )
    if role.scope != RoleScope.GLOBAL_INTERNAL.value:
        raise RoleScopeViolationError(
            "Organization-scoped roles cannot be assigned globally"
        )


def validate_membership_assignment(user: User, role: Role) -> None:
    """Enforce that only customer accounts receive organization-scoped roles via memberships."""
    if user.account_type != AccountType.CUSTOMER.value:
        raise RoleScopeViolationError(
            "Internal accounts cannot hold customer organization membership roles"
        )
    if role.scope != RoleScope.ORGANIZATION.value:
        raise RoleScopeViolationError(
            "Global internal roles cannot be assigned as organization membership roles"
        )


def is_user_active(user: User) -> bool:
    """Return True only when user account status is active."""
    return user.status == AccountStatus.ACTIVE.value


def is_organization_active(organization: Organization) -> bool:
    """Return True only when organization status is active."""
    return organization.status == OrganizationStatus.ACTIVE.value


def is_membership_active(membership: OrganizationMembership) -> bool:
    """Return True only when membership status is active (never invited/suspended/removed)."""
    return membership.status == MembershipStatus.ACTIVE.value


def is_effective_membership(
    user: User,
    organization: Organization,
    membership: OrganizationMembership,
) -> bool:
    """Return True only when user, organization, and membership are all active and linked."""
    if membership.user_id != user.id or membership.organization_id != organization.id:
        return False
    return (
        is_user_active(user)
        and is_organization_active(organization)
        and is_membership_active(membership)
    )
