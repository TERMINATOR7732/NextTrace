"""Domain lifecycle and role-scope enumerations."""

from enum import StrEnum


class AccountType(StrEnum):
    """Distinguishes internal support staff from external customer accounts."""

    INTERNAL = "internal"
    CUSTOMER = "customer"


class AccountStatus(StrEnum):
    """Lifecycle status for user identity accounts."""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    DISABLED = "disabled"


class OrganizationStatus(StrEnum):
    """Lifecycle status for customer organizations."""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    DISABLED = "disabled"


class MembershipStatus(StrEnum):
    """Lifecycle status for a user's membership within a specific organization."""

    INVITED = "invited"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    REMOVED = "removed"


class RoleScope(StrEnum):
    """Separates global internal roles from organization-scoped customer roles."""

    GLOBAL_INTERNAL = "global_internal"
    ORGANIZATION = "organization"


class RoleKey(StrEnum):
    """Canonical NextTrace business role keys."""

    PLATFORM_ADMIN = "platform_admin"
    SUPPORT_MANAGER = "support_manager"
    PRODUCT_SUPPORT_ENGINEER = "product_support_engineer"
    CUSTOMER_ADMIN = "customer_admin"
    CUSTOMER_USER = "customer_user"
