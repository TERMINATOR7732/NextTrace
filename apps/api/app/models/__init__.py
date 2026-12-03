"""SQLAlchemy ORM models for NextTrace identity, organizations, memberships, RBAC, and auth."""

from app.models.auth import (
    AuthAuditEvent,
    AuthLoginAttempt,
    UserCredential,
    UserSession,
)
from app.models.enums import (
    AccountStatus,
    AccountType,
    AuthAuditOutcome,
    AuthEventType,
    CustomerTicketEventType,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
    RoleScope,
    ThrottleScope,
    TicketCategory,
    TicketImpact,
    TicketStatus,
)
from app.models.membership import OrganizationMembership
from app.models.organization import Organization
from app.models.permission import Permission
from app.models.role import Role, RolePermission, UserGlobalRole
from app.models.support_grant import OrganizationSupportGrant
from app.models.ticket import CustomerTicketEvent, Ticket
from app.models.user import User

__all__ = [
    "AccountStatus",
    "AccountType",
    "AuthAuditEvent",
    "AuthAuditOutcome",
    "AuthEventType",
    "AuthLoginAttempt",
    "CustomerTicketEvent",
    "CustomerTicketEventType",
    "MembershipStatus",
    "Organization",
    "OrganizationMembership",
    "OrganizationStatus",
    "OrganizationSupportGrant",
    "Permission",
    "Role",
    "RoleKey",
    "RolePermission",
    "RoleScope",
    "ThrottleScope",
    "Ticket",
    "TicketCategory",
    "TicketImpact",
    "TicketStatus",
    "User",
    "UserCredential",
    "UserGlobalRole",
    "UserSession",
]
