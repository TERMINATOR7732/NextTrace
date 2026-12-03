"""Deterministic, deny-by-default authorization policy evaluation functions."""

import uuid

from app.authorization.constants import KNOWN_PERMISSION_KEYS, PermissionMatchMode
from app.authorization.models import AuthorizationSubject
from app.models.enums import AccountType, RoleKey


def _match_set(
    granted: frozenset[str] | frozenset[RoleKey],
    required: tuple[str, ...] | tuple[RoleKey, ...],
    mode: PermissionMatchMode,
) -> bool:
    if not required:
        return False
    if mode == PermissionMatchMode.ALL:
        return all(item in granted for item in required)
    if mode == PermissionMatchMode.ANY:
        return any(item in granted for item in required)
    return False


def _are_valid_permission_keys(required_permissions: tuple[str, ...]) -> bool:
    if not required_permissions:
        return False
    return all(perm != "*" and perm in KNOWN_PERMISSION_KEYS for perm in required_permissions)


def evaluate_global_role_policy(
    subject: AuthorizationSubject,
    required_roles: tuple[RoleKey, ...],
    *,
    match: PermissionMatchMode = PermissionMatchMode.ANY,
) -> bool:
    """Allow only internal subjects holding the required global internal role(s)."""
    if subject.account_type != AccountType.INTERNAL:
        return False
    return _match_set(subject.global_roles, required_roles, match)


def evaluate_global_permission_policy(
    subject: AuthorizationSubject,
    required_permissions: tuple[str, ...],
    *,
    match: PermissionMatchMode = PermissionMatchMode.ALL,
) -> bool:
    """Allow only internal subjects holding the required global permission(s)."""
    if subject.account_type != AccountType.INTERNAL:
        return False
    if not _are_valid_permission_keys(required_permissions):
        return False
    return _match_set(subject.global_permissions, required_permissions, match)


def evaluate_organization_membership_policy(
    subject: AuthorizationSubject,
    organization_id: uuid.UUID,
) -> bool:
    """Allow only customer subjects with an active resolved membership for organization_id."""
    if subject.account_type != AccountType.CUSTOMER:
        return False
    if subject.organization_context is None:
        return False
    return subject.organization_context.organization_id == organization_id


def evaluate_organization_permission_policy(
    subject: AuthorizationSubject,
    organization_id: uuid.UUID,
    required_permissions: tuple[str, ...],
    *,
    match: PermissionMatchMode = PermissionMatchMode.ALL,
) -> bool:
    """Allow only customer subjects with active org membership and required permission(s)."""
    if not evaluate_organization_membership_policy(subject, organization_id):
        return False
    if not _are_valid_permission_keys(required_permissions):
        return False
    if subject.organization_context is None:
        return False
    return _match_set(subject.organization_context.permissions, required_permissions, match)


def evaluate_permission_policy(
    subject: AuthorizationSubject,
    required_permissions: tuple[str, ...],
    *,
    organization_id: uuid.UUID | None = None,
    match: PermissionMatchMode = PermissionMatchMode.ALL,
) -> bool:
    """Dispatch explicitly to organization-scoped or global-internal permission evaluation."""
    if organization_id is not None:
        return evaluate_organization_permission_policy(
            subject,
            organization_id,
            required_permissions,
            match=match,
        )
    return evaluate_global_permission_policy(
        subject,
        required_permissions,
        match=match,
    )
