"""Typed TenantContext abstraction separating customer membership from internal support access."""

import uuid
from dataclasses import dataclass
from enum import StrEnum

from app.models.enums import AccountType, RoleKey


class TenantAccessKind(StrEnum):
    """Explicit authorization basis for accessing a tenant organization."""

    CUSTOMER_MEMBERSHIP = "customer_membership"
    INTERNAL_SUPPORT_GRANT = "internal_support_grant"


@dataclass(frozen=True)
class TenantContext:
    """Immutable, request-scoped tenant context derived from authoritative backend checks."""

    organization_id: uuid.UUID
    actor_user_id: uuid.UUID
    actor_account_type: AccountType
    access_kind: TenantAccessKind
    effective_role_key: RoleKey
    permissions: frozenset[str]
    membership_id: uuid.UUID | None = None
    support_grant_id: uuid.UUID | None = None
