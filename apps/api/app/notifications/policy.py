"""Event-to-recipient policy, authorization checks, and preference defaults for M12."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.authorization.service import resolve_global_authorization
from app.models.enums import (
    AccountStatus,
    AccountType,
    MembershipStatus,
    NotificationAudience,
    NotificationCategory,
    NotificationEventType,
    RoleKey,
)
from app.models.membership import OrganizationMembership
from app.models.mixins import utc_now
from app.models.role import Role, UserGlobalRole
from app.models.support_grant import OrganizationSupportGrant
from app.models.user import User


@dataclass(frozen=True)
class EventPolicySpec:
    """Authoritative routing and preference policy for one notification event type."""

    audience: NotificationAudience
    category: NotificationCategory
    is_mandatory: bool = False
    is_non_essential: bool = False


@dataclass(frozen=True)
class CategoryMetadata:
    """User-facing metadata and access boundary for a preference category."""

    category: NotificationCategory
    label: str
    description: str
    customer_allowed: bool
    is_mandatory: bool


CATEGORY_METADATA: dict[NotificationCategory, CategoryMetadata] = {
    NotificationCategory.TICKET_UPDATES: CategoryMetadata(
        category=NotificationCategory.TICKET_UPDATES,
        label="Ticket Updates",
        description="Ticket creation, assignments, status changes, and replies.",
        customer_allowed=True,
        is_mandatory=False,
    ),
    NotificationCategory.INCIDENT_UPDATES: CategoryMetadata(
        category=NotificationCategory.INCIDENT_UPDATES,
        label="Incident & Service Updates",
        description="Service announcements, incident updates, and severity changes.",
        customer_allowed=True,
        is_mandatory=False,
    ),
    NotificationCategory.SLA_ESCALATIONS: CategoryMetadata(
        category=NotificationCategory.SLA_ESCALATIONS,
        label="SLA Warnings & Escalations",
        description="Internal SLA breach warnings, breaches, and escalation alerts.",
        customer_allowed=False,
        is_mandatory=False,
    ),
    NotificationCategory.KNOWLEDGE_REVIEWS: CategoryMetadata(
        category=NotificationCategory.KNOWLEDGE_REVIEWS,
        label="Knowledge & Runbook Reviews",
        description="Internal knowledge article and runbook peer-review assignments.",
        customer_allowed=False,
        is_mandatory=False,
    ),
    NotificationCategory.SECURITY_ALERTS: CategoryMetadata(
        category=NotificationCategory.SECURITY_ALERTS,
        label="Security Alerts",
        description="Mandatory security-critical platform notifications.",
        customer_allowed=True,
        is_mandatory=True,
    ),
}

EVENT_POLICY_MAP: dict[NotificationEventType, EventPolicySpec] = {
    # Customer-facing events
    NotificationEventType.TICKET_CREATED: EventPolicySpec(
        audience=NotificationAudience.CUSTOMER,
        category=NotificationCategory.TICKET_UPDATES,
        is_non_essential=False,
    ),
    NotificationEventType.TICKET_REPLY_RECEIVED: EventPolicySpec(
        audience=NotificationAudience.CUSTOMER,
        category=NotificationCategory.TICKET_UPDATES,
        is_non_essential=False,
    ),
    NotificationEventType.TICKET_STATUS_CHANGED: EventPolicySpec(
        audience=NotificationAudience.CUSTOMER,
        category=NotificationCategory.TICKET_UPDATES,
        is_non_essential=True,
    ),
    NotificationEventType.TICKET_ENGINEER_ASSIGNED: EventPolicySpec(
        audience=NotificationAudience.CUSTOMER,
        category=NotificationCategory.TICKET_UPDATES,
        is_non_essential=True,
    ),
    NotificationEventType.TICKET_RESOLVED: EventPolicySpec(
        audience=NotificationAudience.CUSTOMER,
        category=NotificationCategory.TICKET_UPDATES,
        is_non_essential=False,
    ),
    NotificationEventType.TICKET_CLOSED: EventPolicySpec(
        audience=NotificationAudience.CUSTOMER,
        category=NotificationCategory.TICKET_UPDATES,
        is_non_essential=True,
    ),
    NotificationEventType.TICKET_CUSTOMER_ACTION_REQUESTED: EventPolicySpec(
        audience=NotificationAudience.CUSTOMER,
        category=NotificationCategory.TICKET_UPDATES,
        is_non_essential=False,
    ),
    NotificationEventType.INCIDENT_CUSTOMER_ANNOUNCEMENT: EventPolicySpec(
        audience=NotificationAudience.CUSTOMER,
        category=NotificationCategory.INCIDENT_UPDATES,
        is_non_essential=False,
    ),
    NotificationEventType.INCIDENT_CUSTOMER_UPDATE: EventPolicySpec(
        audience=NotificationAudience.CUSTOMER,
        category=NotificationCategory.INCIDENT_UPDATES,
        is_non_essential=False,
    ),
    # Internal support events
    NotificationEventType.INTERNAL_TICKET_ASSIGNED: EventPolicySpec(
        audience=NotificationAudience.INTERNAL,
        category=NotificationCategory.TICKET_UPDATES,
        is_non_essential=False,
    ),
    NotificationEventType.INTERNAL_TICKET_UNASSIGNED_CREATED: EventPolicySpec(
        audience=NotificationAudience.INTERNAL,
        category=NotificationCategory.TICKET_UPDATES,
        is_non_essential=False,
    ),
    NotificationEventType.INTERNAL_TICKET_CUSTOMER_REPLY: EventPolicySpec(
        audience=NotificationAudience.INTERNAL,
        category=NotificationCategory.TICKET_UPDATES,
        is_non_essential=False,
    ),
    NotificationEventType.INTERNAL_SLA_APPROACHING_BREACH: EventPolicySpec(
        audience=NotificationAudience.INTERNAL,
        category=NotificationCategory.SLA_ESCALATIONS,
        is_non_essential=False,
    ),
    NotificationEventType.INTERNAL_SLA_BREACHED: EventPolicySpec(
        audience=NotificationAudience.INTERNAL,
        category=NotificationCategory.SLA_ESCALATIONS,
        is_non_essential=False,
    ),
    NotificationEventType.INTERNAL_ESCALATION_CREATED: EventPolicySpec(
        audience=NotificationAudience.INTERNAL,
        category=NotificationCategory.SLA_ESCALATIONS,
        is_non_essential=False,
    ),
    NotificationEventType.INTERNAL_ESCALATION_UPDATED: EventPolicySpec(
        audience=NotificationAudience.INTERNAL,
        category=NotificationCategory.SLA_ESCALATIONS,
        is_non_essential=True,
    ),
    NotificationEventType.INTERNAL_INCIDENT_CREATED: EventPolicySpec(
        audience=NotificationAudience.INTERNAL,
        category=NotificationCategory.INCIDENT_UPDATES,
        is_non_essential=False,
    ),
    NotificationEventType.INTERNAL_INCIDENT_SEVERITY_CHANGED: EventPolicySpec(
        audience=NotificationAudience.INTERNAL,
        category=NotificationCategory.INCIDENT_UPDATES,
        is_non_essential=False,
    ),
    NotificationEventType.INTERNAL_INCIDENT_ACTION_REQUIRED: EventPolicySpec(
        audience=NotificationAudience.INTERNAL,
        category=NotificationCategory.INCIDENT_UPDATES,
        is_non_essential=False,
    ),
    NotificationEventType.INTERNAL_KNOWLEDGE_REVIEW_ASSIGNED: EventPolicySpec(
        audience=NotificationAudience.INTERNAL,
        category=NotificationCategory.KNOWLEDGE_REVIEWS,
        is_non_essential=True,
    ),
    NotificationEventType.INTERNAL_RUNBOOK_REVIEW_ASSIGNED: EventPolicySpec(
        audience=NotificationAudience.INTERNAL,
        category=NotificationCategory.KNOWLEDGE_REVIEWS,
        is_non_essential=True,
    ),
    # Mandatory security-critical notifications
    NotificationEventType.SECURITY_ALERT: EventPolicySpec(
        audience=NotificationAudience.CUSTOMER,
        category=NotificationCategory.SECURITY_ALERTS,
        is_mandatory=True,
        is_non_essential=False,
    ),
}


def allowed_categories_for_account_type(account_type: str) -> list[NotificationCategory]:
    """Return preference categories configurable for the user's account type."""
    if account_type == AccountType.INTERNAL.value:
        return list(CATEGORY_METADATA.keys())
    return [cat for cat, meta in CATEGORY_METADATA.items() if meta.customer_allowed]


def resolve_notification_resource_path(
    *,
    audience: str,
    resource_type: str,
    resource_id: uuid.UUID | None,
) -> str | None:
    """Compute canonical, safe frontend navigation path; never trusts client URLs."""
    if resource_id is None:
        return None
    rid = str(resource_id)
    if audience == NotificationAudience.CUSTOMER.value:
        if resource_type == "ticket":
            return f"/portal/tickets/{rid}"
        if resource_type == "incident":
            return "/portal/incidents"
        return "/portal"

    if resource_type in {"ticket", "escalation"}:
        return f"/internal/tickets/{rid}"
    if resource_type == "incident":
        return f"/internal/incidents/{rid}"
    if resource_type == "knowledge_article":
        return f"/internal/knowledge/{rid}"
    if resource_type == "runbook":
        return f"/internal/runbooks/{rid}"
    return "/internal"


def verify_recipient_eligibility(
    session: Session,
    *,
    user_id: uuid.UUID,
    audience: NotificationAudience,
    organization_id: uuid.UUID | None,
    is_mandatory: bool = False,
) -> User | None:
    """Verify recipient is active and still authorized for the audience & organization."""
    user = session.get(User, user_id)
    if user is None or user.status != AccountStatus.ACTIVE.value:
        return None

    if is_mandatory:
        # Mandatory security alerts apply to any active user regardless of audience label.
        if organization_id is None:
            return user
        if user.account_type == AccountType.CUSTOMER.value:
            mem = session.scalar(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == organization_id,
                    OrganizationMembership.user_id == user.id,
                    OrganizationMembership.status == MembershipStatus.ACTIVE.value,
                )
            )
            return user if mem is not None else None
        return user

    if audience == NotificationAudience.CUSTOMER:
        if user.account_type != AccountType.CUSTOMER.value or organization_id is None:
            return None
        mem = session.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.user_id == user.id,
                OrganizationMembership.status == MembershipStatus.ACTIVE.value,
            )
        )
        return user if mem is not None else None

    # Internal audience
    if user.account_type != AccountType.INTERNAL.value:
        return None
    if organization_id is None:
        return user

    global_roles, _ = resolve_global_authorization(session, user=user)
    if RoleKey.PLATFORM_ADMIN in global_roles:
        return user

    now = utc_now()
    grant = session.scalar(
        select(OrganizationSupportGrant).where(
            OrganizationSupportGrant.organization_id == organization_id,
            OrganizationSupportGrant.user_id == user.id,
            OrganizationSupportGrant.revoked_at.is_(None),
            OrganizationSupportGrant.expires_at > now,
        )
    )
    return user if grant is not None else None


def resolve_customer_org_recipients(
    session: Session,
    *,
    organization_id: uuid.UUID,
) -> list[User]:
    """Return all active customer users with an active membership in organization_id."""
    stmt = (
        select(User)
        .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
        .where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.status == MembershipStatus.ACTIVE.value,
            User.account_type == AccountType.CUSTOMER.value,
            User.status == AccountStatus.ACTIVE.value,
        )
    )
    return list({u.id: u for u in session.scalars(stmt).all()}.values())


def resolve_internal_org_recipients(
    session: Session,
    *,
    organization_id: uuid.UUID,
    preferred_user_id: uuid.UUID | None = None,
    exclude_user_id: uuid.UUID | None = None,
) -> list[User]:
    """Resolve active internal support recipients authorized for organization_id."""
    if preferred_user_id is not None:
        eligible = verify_recipient_eligibility(
            session,
            user_id=preferred_user_id,
            audience=NotificationAudience.INTERNAL,
            organization_id=organization_id,
        )
        if eligible is not None and eligible.id != exclude_user_id:
            return [eligible]
        return []

    now = utc_now()
    stmt = (
        select(User)
        .join(OrganizationSupportGrant, OrganizationSupportGrant.user_id == User.id)
        .where(
            OrganizationSupportGrant.organization_id == organization_id,
            OrganizationSupportGrant.revoked_at.is_(None),
            OrganizationSupportGrant.expires_at > now,
            User.account_type == AccountType.INTERNAL.value,
            User.status == AccountStatus.ACTIVE.value,
        )
    )
    users = {u.id: u for u in session.scalars(stmt).all()}
    if exclude_user_id is not None:
        users.pop(exclude_user_id, None)
    return list(users.values())


def resolve_internal_role_recipients(
    session: Session,
    *,
    role_keys: tuple[RoleKey, ...],
    exclude_user_id: uuid.UUID | None = None,
) -> list[User]:
    """Resolve active internal users holding any of the given global role keys."""
    stmt = (
        select(User)
        .join(UserGlobalRole, UserGlobalRole.user_id == User.id)
        .join(Role, Role.id == UserGlobalRole.role_id)
        .where(
            Role.key.in_([rk.value for rk in role_keys]),
            User.account_type == AccountType.INTERNAL.value,
            User.status == AccountStatus.ACTIVE.value,
        )
    )
    users = {u.id: u for u in session.scalars(stmt).all()}
    if exclude_user_id is not None:
        users.pop(exclude_user_id, None)
    return list(users.values())
