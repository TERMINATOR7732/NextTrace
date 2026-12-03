"""Typed authorization subject and organization context models."""

import uuid
from dataclasses import dataclass

from app.models.enums import AccountType, RoleKey


@dataclass(frozen=True)
class OrganizationAuthorizationContext:
    """Authoritative organization-scoped role and permissions resolved from database."""

    organization_id: uuid.UUID
    membership_id: uuid.UUID
    role_key: RoleKey
    permissions: frozenset[str]


@dataclass(frozen=True)
class AuthorizationSubject:
    """Immutable authorization subject resolved from session user and database records."""

    user_id: uuid.UUID
    account_type: AccountType
    global_roles: frozenset[RoleKey]
    global_permissions: frozenset[str]
    organization_context: OrganizationAuthorizationContext | None = None
