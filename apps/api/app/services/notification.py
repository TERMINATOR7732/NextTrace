"""Notification orchestration, inbox queries, preferences, and safe workflow emitters."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.domain_errors import DomainValidationError, NotFoundError
from app.core.logging import get_correlation_id
from app.models.enums import (
    AccountType,
    NotificationAudience,
    NotificationCategory,
    NotificationChannel,
    NotificationEventType,
    OutboxDeliveryState,
    RoleKey,
    TicketMessageVisibility,
    TicketStatus,
)
from app.models.incident import Incident, IncidentOrganization
from app.models.mixins import utc_now
from app.models.notification import (
    Notification,
    NotificationOutbox,
    NotificationPreference,
    NotificationPreferenceAuditEvent,
)
from app.models.sla import TicketEscalation
from app.models.ticket import Ticket, TicketMessage
from app.models.user import User
from app.notifications.outbox import enqueue_notifications
from app.notifications.policy import (
    CATEGORY_METADATA,
    allowed_categories_for_account_type,
    resolve_customer_org_recipients,
    resolve_internal_org_recipients,
    resolve_internal_role_recipients,
    resolve_notification_resource_path,
    verify_recipient_eligibility,
)
from app.schemas.notification import (
    NotificationDeliveryHealthResponse,
    NotificationListResponse,
    NotificationMarkAllReadResponse,
    NotificationPreferenceItem,
    NotificationPreferenceListResponse,
    NotificationPreferenceUpdateRequest,
    NotificationRead,
    NotificationUnreadCountResponse,
)
from app.tenancy.context import set_postgres_actor_context, set_postgres_tenant_context

logger = logging.getLogger("app.services.notification")


def _safe_enqueue(
    session: Session,
    *,
    event_type: NotificationEventType,
    recipients: list[User],
    organization_id: uuid.UUID | None,
    resource_type: str,
    resource_id: uuid.UUID | None,
    dedup_key: str,
    template_vars: dict[str, Any],
    settings: Settings | None = None,
) -> int:
    """Enqueue notifications inside a savepoint so failures never abort business writes."""
    if not recipients:
        return 0
    resolved_settings = settings or get_settings()
    try:
        with session.begin_nested():
            return enqueue_notifications(
                session,
                event_type=event_type,
                recipients=recipients,
                organization_id=organization_id,
                resource_type=resource_type,
                resource_id=resource_id,
                dedup_key=dedup_key,
                template_vars=template_vars,
                settings=resolved_settings,
            )
    except Exception:  # pragma: no cover - defensive isolation
        logger.exception(
            "Failed to enqueue notifications safely; underlying transaction preserved",
            extra={"event_type": event_type.value, "resource_type": resource_type},
        )
        return 0


# ---------------------------------------------------------------------------
# Domain Workflow Emitters (called inside existing business transactions)
# ---------------------------------------------------------------------------


def emit_ticket_created(
    session: Session,
    *,
    ticket: Ticket,
    settings: Settings | None = None,
) -> None:
    """Notify customer org members and authorized internal support staff of a new ticket."""
    customer_recipients = resolve_customer_org_recipients(
        session, organization_id=ticket.organization_id
    )
    _safe_enqueue(
        session,
        event_type=NotificationEventType.TICKET_CREATED,
        recipients=customer_recipients,
        organization_id=ticket.organization_id,
        resource_type="ticket",
        resource_id=ticket.id,
        dedup_key=f"ticket:{ticket.id}:created",
        template_vars={"reference": ticket.reference},
        settings=settings,
    )

    internal_recipients = resolve_internal_org_recipients(
        session, organization_id=ticket.organization_id
    )
    _safe_enqueue(
        session,
        event_type=NotificationEventType.INTERNAL_TICKET_UNASSIGNED_CREATED,
        recipients=internal_recipients,
        organization_id=ticket.organization_id,
        resource_type="ticket",
        resource_id=ticket.id,
        dedup_key=f"ticket:{ticket.id}:unassigned_created",
        template_vars={"reference": ticket.reference},
        settings=settings,
    )


def emit_ticket_assigned(
    session: Session,
    *,
    ticket: Ticket,
    assignee: User | None,
    assignment_seq: str,
    settings: Settings | None = None,
) -> None:
    """Notify newly assigned engineer and customer (with customer-visible display name only)."""
    if assignee is None:
        return
    _safe_enqueue(
        session,
        event_type=NotificationEventType.INTERNAL_TICKET_ASSIGNED,
        recipients=[assignee],
        organization_id=ticket.organization_id,
        resource_type="ticket",
        resource_id=ticket.id,
        dedup_key=f"ticket:{ticket.id}:assigned:{assignee.id}:{assignment_seq}",
        template_vars={"reference": ticket.reference},
        settings=settings,
    )

    if (
        assignee.is_active
        and assignee.account_type == AccountType.INTERNAL.value
        and assignee.display_name
    ):
        customer_recipients = resolve_customer_org_recipients(
            session, organization_id=ticket.organization_id
        )
        _safe_enqueue(
            session,
            event_type=NotificationEventType.TICKET_ENGINEER_ASSIGNED,
            recipients=customer_recipients,
            organization_id=ticket.organization_id,
            resource_type="ticket",
            resource_id=ticket.id,
            dedup_key=f"ticket:{ticket.id}:cust_assigned:{assignee.id}:{assignment_seq}",
            template_vars={
                "reference": ticket.reference,
                "engineer_name": assignee.display_name,
            },
            settings=settings,
        )


def emit_ticket_status_changed(
    session: Session,
    *,
    ticket: Ticket,
    new_status: TicketStatus,
    transition_seq: str,
    settings: Settings | None = None,
) -> None:
    """Notify customer org members of status changes, resolution, closure, or action requests."""
    if new_status == TicketStatus.RESOLVED:
        event_type = NotificationEventType.TICKET_RESOLVED
    elif new_status == TicketStatus.CLOSED:
        event_type = NotificationEventType.TICKET_CLOSED
    elif new_status == TicketStatus.WAITING_ON_CUSTOMER:
        event_type = NotificationEventType.TICKET_CUSTOMER_ACTION_REQUESTED
    else:
        event_type = NotificationEventType.TICKET_STATUS_CHANGED

    customer_recipients = resolve_customer_org_recipients(
        session, organization_id=ticket.organization_id
    )
    _safe_enqueue(
        session,
        event_type=event_type,
        recipients=customer_recipients,
        organization_id=ticket.organization_id,
        resource_type="ticket",
        resource_id=ticket.id,
        dedup_key=f"ticket:{ticket.id}:status:{new_status.value}:{transition_seq}",
        template_vars={"reference": ticket.reference, "status": new_status.value},
        settings=settings,
    )


def emit_ticket_message_added(
    session: Session,
    *,
    ticket: Ticket,
    message: TicketMessage,
    visibility: TicketMessageVisibility,
    settings: Settings | None = None,
) -> None:
    """Notify customers only on customer-visible replies; never on internal notes."""
    if visibility != TicketMessageVisibility.CUSTOMER_REPLY:
        return

    customer_recipients = resolve_customer_org_recipients(
        session, organization_id=ticket.organization_id
    )
    _safe_enqueue(
        session,
        event_type=NotificationEventType.TICKET_REPLY_RECEIVED,
        recipients=customer_recipients,
        organization_id=ticket.organization_id,
        resource_type="ticket",
        resource_id=ticket.id,
        dedup_key=f"ticket:{ticket.id}:reply:{message.id}",
        template_vars={"reference": ticket.reference},
        settings=settings,
    )


def emit_sla_event_notification(
    session: Session,
    *,
    ticket: Ticket,
    event_type: NotificationEventType,
    dedup_key: str,
    settings: Settings | None = None,
) -> None:
    """Notify authorized internal support personnel of SLA warning or breach."""
    recipients = resolve_internal_org_recipients(
        session,
        organization_id=ticket.organization_id,
        preferred_user_id=ticket.assigned_engineer_user_id,
    )
    if not recipients:
        recipients = resolve_internal_org_recipients(
            session, organization_id=ticket.organization_id
        )
    _safe_enqueue(
        session,
        event_type=event_type,
        recipients=recipients,
        organization_id=ticket.organization_id,
        resource_type="ticket",
        resource_id=ticket.id,
        dedup_key=dedup_key,
        template_vars={"reference": ticket.reference},
        settings=settings,
    )


def emit_escalation_notification(
    session: Session,
    *,
    escalation: TicketEscalation,
    ticket: Ticket,
    event_type: NotificationEventType,
    status_label: str,
    settings: Settings | None = None,
) -> None:
    """Notify escalation target or authorized internal org support staff."""
    recipients = resolve_internal_org_recipients(
        session,
        organization_id=escalation.organization_id,
        preferred_user_id=escalation.target_user_id,
    )
    if not recipients:
        recipients = resolve_internal_org_recipients(
            session, organization_id=escalation.organization_id
        )
    _safe_enqueue(
        session,
        event_type=event_type,
        recipients=recipients,
        organization_id=escalation.organization_id,
        resource_type="escalation",
        resource_id=ticket.id,
        dedup_key=f"escalation:{escalation.id}:{status_label}",
        template_vars={"reference": ticket.reference, "status": status_label},
        settings=settings,
    )


def emit_incident_internal_event(
    session: Session,
    *,
    incident: Incident,
    event_type: NotificationEventType,
    dedup_key: str,
    settings: Settings | None = None,
) -> None:
    """Notify internal staff authorized for linked organizations (or support managers)."""
    org_ids = list(
        session.scalars(
            select(IncidentOrganization.organization_id).where(
                IncidentOrganization.incident_id == incident.id
            )
        ).all()
    )
    if org_ids:
        for org_id in org_ids:
            recipients = resolve_internal_org_recipients(session, organization_id=org_id)
            _safe_enqueue(
                session,
                event_type=event_type,
                recipients=recipients,
                organization_id=org_id,
                resource_type="incident",
                resource_id=incident.id,
                dedup_key=f"{dedup_key}:{org_id}",
                template_vars={
                    "incident_reference": incident.reference,
                    "severity": incident.severity,
                },
                settings=settings,
            )
        return

    managers = resolve_internal_role_recipients(
        session,
        role_keys=(RoleKey.SUPPORT_MANAGER, RoleKey.PLATFORM_ADMIN),
    )
    _safe_enqueue(
        session,
        event_type=event_type,
        recipients=managers,
        organization_id=None,
        resource_type="incident",
        resource_id=incident.id,
        dedup_key=dedup_key,
        template_vars={
            "incident_reference": incident.reference,
            "severity": incident.severity,
        },
        settings=settings,
    )


def emit_incident_customer_update(
    session: Session,
    *,
    incident: Incident,
    organization_ids: list[uuid.UUID],
    update_seq: str,
    is_announcement: bool = False,
    settings: Settings | None = None,
) -> None:
    """Notify active customer members of linked organizations of a customer-visible update."""
    event_type = (
        NotificationEventType.INCIDENT_CUSTOMER_ANNOUNCEMENT
        if is_announcement
        else NotificationEventType.INCIDENT_CUSTOMER_UPDATE
    )
    for org_id in organization_ids:
        recipients = resolve_customer_org_recipients(session, organization_id=org_id)
        _safe_enqueue(
            session,
            event_type=event_type,
            recipients=recipients,
            organization_id=org_id,
            resource_type="incident",
            resource_id=incident.id,
            dedup_key=f"incident:{incident.id}:cust_update:{org_id}:{update_seq}",
            template_vars={"incident_reference": incident.reference},
            settings=settings,
        )


def emit_knowledge_review_requested(
    session: Session,
    *,
    resource_type: str,
    resource_id: uuid.UUID,
    reference: str,
    organization_id: uuid.UUID | None,
    submitter_id: uuid.UUID,
    revision_number: int,
    settings: Settings | None = None,
) -> None:
    """Notify eligible internal reviewers when an article or runbook is submitted for review."""
    event_type = (
        NotificationEventType.INTERNAL_RUNBOOK_REVIEW_ASSIGNED
        if resource_type == "runbook"
        else NotificationEventType.INTERNAL_KNOWLEDGE_REVIEW_ASSIGNED
    )
    reviewers = resolve_internal_role_recipients(
        session,
        role_keys=(RoleKey.SUPPORT_MANAGER, RoleKey.PLATFORM_ADMIN),
        exclude_user_id=submitter_id,
    )
    _safe_enqueue(
        session,
        event_type=event_type,
        recipients=reviewers,
        organization_id=organization_id,
        resource_type=resource_type,
        resource_id=resource_id,
        dedup_key=f"{resource_type}:{resource_id}:review:v{revision_number}",
        template_vars={"kb_reference": reference},
        settings=settings,
    )


# ---------------------------------------------------------------------------
# Inbox & Preference API Service Operations
# ---------------------------------------------------------------------------


def _expected_audience(user: User) -> NotificationAudience:
    if user.account_type == AccountType.INTERNAL.value:
        return NotificationAudience.INTERNAL
    return NotificationAudience.CUSTOMER


def _to_notification_read(item: Notification) -> NotificationRead:
    return NotificationRead(
        id=item.id,
        organization_id=item.organization_id,
        audience=NotificationAudience(item.audience),
        event_type=item.event_type,
        category=NotificationCategory(item.category),
        channel=NotificationChannel(item.channel),
        title=item.title,
        safe_summary=item.safe_summary,
        resource_type=item.resource_type,
        resource_id=item.resource_id,
        resource_path=resolve_notification_resource_path(
            audience=item.audience,
            resource_type=item.resource_type,
            resource_id=item.resource_id,
        ),
        is_mandatory=item.is_mandatory,
        read_at=item.read_at,
        created_at=item.created_at,
    )


def list_user_notifications(
    session: Session,
    *,
    user: User,
    unread_only: bool = False,
    limit: int = 20,
    offset: int = 0,
) -> NotificationListResponse:
    """List authorized in-app notifications for the authenticated user."""
    set_postgres_actor_context(session, actor_user_id=user.id)
    audience = _expected_audience(user)
    base_filters = [
        Notification.recipient_user_id == user.id,
        Notification.audience == audience.value,
        Notification.channel == NotificationChannel.IN_APP.value,
    ]
    unread_count = int(
        session.scalar(
            select(func.count(Notification.id)).where(
                *base_filters, Notification.read_at.is_(None)
            )
        )
        or 0
    )

    query_filters = list(base_filters)
    if unread_only:
        query_filters.append(Notification.read_at.is_(None))

    total = int(session.scalar(select(func.count(Notification.id)).where(*query_filters)) or 0)
    rows = list(
        session.scalars(
            select(Notification)
            .where(*query_filters)
            .order_by(Notification.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )

    authorized_items: list[NotificationRead] = []
    for row in rows:
        # Re-verify current tenant authorization before exposing resource navigation.
        if row.organization_id is not None:
            set_postgres_tenant_context(
                session, organization_id=row.organization_id, actor_user_id=user.id
            )
        eligible = verify_recipient_eligibility(
            session,
            user_id=user.id,
            audience=audience,
            organization_id=row.organization_id,
            is_mandatory=row.is_mandatory,
        )
        if eligible is not None:
            authorized_items.append(_to_notification_read(row))

    return NotificationListResponse(
        items=authorized_items,
        total=total,
        unread_count=unread_count,
        limit=limit,
        offset=offset,
    )


def get_unread_notification_count(
    session: Session,
    *,
    user: User,
) -> NotificationUnreadCountResponse:
    """Return unread in-app notification count for the authenticated user."""
    set_postgres_actor_context(session, actor_user_id=user.id)
    audience = _expected_audience(user)
    count = int(
        session.scalar(
            select(func.count(Notification.id)).where(
                Notification.recipient_user_id == user.id,
                Notification.audience == audience.value,
                Notification.channel == NotificationChannel.IN_APP.value,
                Notification.read_at.is_(None),
            )
        )
        or 0
    )
    return NotificationUnreadCountResponse(unread_count=count)


def mark_notification_read(
    session: Session,
    *,
    user: User,
    notification_id: uuid.UUID,
) -> NotificationRead:
    """Mark one authorized notification as read; return 404 if not found or unauthorized."""
    set_postgres_actor_context(session, actor_user_id=user.id)
    audience = _expected_audience(user)
    item = session.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.recipient_user_id == user.id,
            Notification.audience == audience.value,
        )
    )
    if item is None:
        raise NotFoundError("Notification not found.")

    if item.organization_id is not None:
        set_postgres_tenant_context(
            session, organization_id=item.organization_id, actor_user_id=user.id
        )
    eligible = verify_recipient_eligibility(
        session,
        user_id=user.id,
        audience=audience,
        organization_id=item.organization_id,
        is_mandatory=item.is_mandatory,
    )
    if eligible is None:
        raise NotFoundError("Notification not found.")

    if item.read_at is None:
        item.read_at = utc_now()
        session.flush()
        result = _to_notification_read(item)
        session.commit()
        return result
    return _to_notification_read(item)


def mark_all_notifications_read(
    session: Session,
    *,
    user: User,
) -> NotificationMarkAllReadResponse:
    """Mark all unread in-app notifications for the authenticated user as read."""
    set_postgres_actor_context(session, actor_user_id=user.id)
    audience = _expected_audience(user)
    now = utc_now()
    result = session.execute(
        update(Notification)
        .where(
            Notification.recipient_user_id == user.id,
            Notification.audience == audience.value,
            Notification.channel == NotificationChannel.IN_APP.value,
            Notification.read_at.is_(None),
        )
        .values(read_at=now, updated_at=now)
    )
    session.commit()
    return NotificationMarkAllReadResponse(updated_count=int(getattr(result, "rowcount", 0) or 0))


def get_user_notification_preferences(
    session: Session,
    *,
    user: User,
    settings: Settings,
) -> NotificationPreferenceListResponse:
    """Return effective notification preferences scoped to the user's account type."""
    set_postgres_actor_context(session, actor_user_id=user.id)
    allowed = allowed_categories_for_account_type(user.account_type)
    stored = {
        pref.category: pref
        for pref in session.scalars(
            select(NotificationPreference).where(NotificationPreference.user_id == user.id)
        ).all()
    }
    email_configured = bool(
        settings.notification_email_enabled and settings.notification_email_provider != "disabled"
    )
    items: list[NotificationPreferenceItem] = []
    for cat in allowed:
        meta = CATEGORY_METADATA[cat]
        pref = stored.get(cat.value)
        if meta.is_mandatory:
            items.append(
                NotificationPreferenceItem(
                    category=cat,
                    label=meta.label,
                    description=meta.description,
                    in_app_enabled=True,
                    email_enabled=email_configured if pref is None else pref.email_enabled,
                    non_essential_enabled=True,
                    is_mandatory=True,
                    email_provider_configured=email_configured,
                )
            )
        else:
            items.append(
                NotificationPreferenceItem(
                    category=cat,
                    label=meta.label,
                    description=meta.description,
                    in_app_enabled=True if pref is None else bool(pref.in_app_enabled),
                    email_enabled=False if pref is None else bool(pref.email_enabled),
                    non_essential_enabled=(
                        True if pref is None else bool(pref.non_essential_enabled)
                    ),
                    is_mandatory=False,
                    email_provider_configured=email_configured,
                )
            )
    return NotificationPreferenceListResponse(items=items)


def update_user_notification_preferences(
    session: Session,
    *,
    user: User,
    payload: NotificationPreferenceUpdateRequest,
    settings: Settings,
) -> NotificationPreferenceListResponse:
    """Update preferences with strict role-category boundaries and mandatory alert guards."""
    set_postgres_actor_context(session, actor_user_id=user.id)
    allowed = set(allowed_categories_for_account_type(user.account_type))
    corr_id = get_correlation_id()

    for entry in payload.preferences:
        if entry.category not in allowed:
            raise DomainValidationError(
                f"Notification category '{entry.category.value}' is not configurable for your role."
            )
        meta = CATEGORY_METADATA[entry.category]
        if meta.is_mandatory and (not entry.in_app_enabled or not entry.non_essential_enabled):
            raise DomainValidationError(
                "Mandatory security alerts cannot be disabled."
            )

        existing = session.scalar(
            select(NotificationPreference).where(
                NotificationPreference.user_id == user.id,
                NotificationPreference.category == entry.category.value,
            )
        )
        if existing is None:
            existing = NotificationPreference(
                user_id=user.id,
                organization_id=None,
                category=entry.category.value,
                in_app_enabled=entry.in_app_enabled,
                email_enabled=entry.email_enabled,
                non_essential_enabled=entry.non_essential_enabled,
            )
            session.add(existing)
        else:
            existing.in_app_enabled = entry.in_app_enabled
            existing.email_enabled = entry.email_enabled
            existing.non_essential_enabled = entry.non_essential_enabled

        session.add(
            NotificationPreferenceAuditEvent(
                user_id=user.id,
                actor_user_id=user.id,
                organization_id=None,
                category=entry.category.value,
                changes_json={
                    "in_app_enabled": entry.in_app_enabled,
                    "email_enabled": entry.email_enabled,
                    "non_essential_enabled": entry.non_essential_enabled,
                },
                correlation_id=corr_id,
            )
        )

    session.commit()
    return get_user_notification_preferences(session, user=user, settings=settings)


def get_notification_delivery_health(
    session: Session,
    *,
    settings: Settings,
) -> NotificationDeliveryHealthResponse:
    """Return aggregate outbox queue health and safe error codes for internal admins."""
    now = utc_now()
    counts_rows = session.execute(
        select(NotificationOutbox.delivery_state, func.count(NotificationOutbox.id)).group_by(
            NotificationOutbox.delivery_state
        )
    ).all()
    counts = {str(state): int(cnt) for state, cnt in counts_rows}

    expired_leases = int(
        session.scalar(
            select(func.count(NotificationOutbox.id)).where(
                NotificationOutbox.delivery_state == OutboxDeliveryState.PROCESSING.value,
                NotificationOutbox.lease_expires_at.is_not(None),
                NotificationOutbox.lease_expires_at <= now,
            )
        )
        or 0
    )

    recent_errors = list(
        session.scalars(
            select(NotificationOutbox.last_error_code)
            .where(NotificationOutbox.last_error_code.is_not(None))
            .order_by(NotificationOutbox.updated_at.desc())
            .limit(10)
        ).all()
    )
    unique_errors = list(dict.fromkeys(str(code) for code in recent_errors if code))

    return NotificationDeliveryHealthResponse(
        pending_count=counts.get(OutboxDeliveryState.PENDING.value, 0),
        processing_count=counts.get(OutboxDeliveryState.PROCESSING.value, 0),
        delivered_count=counts.get(OutboxDeliveryState.DELIVERED.value, 0),
        failed_count=counts.get(OutboxDeliveryState.FAILED.value, 0),
        cancelled_count=counts.get(OutboxDeliveryState.CANCELLED.value, 0),
        permanently_failed_count=counts.get(OutboxDeliveryState.PERMANENTLY_FAILED.value, 0),
        expired_lease_count=expired_leases,
        email_enabled=settings.notification_email_enabled,
        email_provider=settings.notification_email_provider,
        recent_error_codes=unique_errors,
    )
