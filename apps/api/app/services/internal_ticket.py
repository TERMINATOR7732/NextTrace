"""Internal support engineering ticket workflow service layer."""

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.authorization.service import resolve_global_authorization
from app.core.domain_errors import DomainValidationError, NotFoundError, RoleScopeViolationError
from app.models.enums import (
    AccountStatus,
    AccountType,
    CustomerTicketEventType,
    OrganizationStatus,
    RoleKey,
    TicketActivityType,
    TicketActivityVisibility,
    TicketCategory,
    TicketImpact,
    TicketMessageVisibility,
    TicketPriority,
    TicketStatus,
    WorkbenchView,
)
from app.models.mixins import utc_now
from app.models.organization import Organization
from app.models.role import Role, UserGlobalRole
from app.models.support_grant import OrganizationSupportGrant
from app.models.ticket import Ticket, TicketActivityEvent, TicketMessage
from app.models.user import User
from app.repositories.identity import UserRepository
from app.repositories.ticket import TicketRepository
from app.schemas.internal_ticket import (
    InternalAssigneeSummary,
    InternalTicketActivityListResponse,
    InternalTicketActivityRead,
    InternalTicketDetail,
    InternalTicketListResponse,
    InternalTicketMessageCreateRequest,
    InternalTicketMessageRead,
    InternalTicketSummary,
    InternalWorkbenchSummaryResponse,
)
from app.services.notification import (
    emit_ticket_assigned,
    emit_ticket_message_added,
    emit_ticket_status_changed,
)
from app.services.sla_engine import (
    handle_internal_public_reply,
    handle_ticket_priority_change,
    handle_ticket_status_change,
)
from app.tenancy.context import (
    bind_tenant_context,
    clear_postgres_tenant_context,
    set_postgres_actor_context,
    set_postgres_tenant_context,
)
from app.tenancy.models import TenantContext
from app.tenancy.service import resolve_tenant_context

ALLOWED_STATUS_TRANSITIONS: dict[TicketStatus, frozenset[TicketStatus]] = {
    TicketStatus.NEW: frozenset({TicketStatus.OPEN}),
    TicketStatus.OPEN: frozenset({TicketStatus.IN_PROGRESS}),
    TicketStatus.IN_PROGRESS: frozenset(
        {TicketStatus.WAITING_ON_CUSTOMER, TicketStatus.RESOLVED}
    ),
    TicketStatus.WAITING_ON_CUSTOMER: frozenset(
        {TicketStatus.IN_PROGRESS, TicketStatus.RESOLVED}
    ),
    TicketStatus.RESOLVED: frozenset({TicketStatus.OPEN, TicketStatus.CLOSED}),
    TicketStatus.CLOSED: frozenset({TicketStatus.OPEN}),
}

_ELIGIBLE_ASSIGNEE_ROLES: frozenset[RoleKey] = frozenset(
    {RoleKey.PRODUCT_SUPPORT_ENGINEER, RoleKey.SUPPORT_MANAGER}
)


def list_authorized_support_organization_ids(
    session: Session,
    *,
    user: User,
) -> list[uuid.UUID]:
    """Return active organization IDs the internal user currently holds valid grants for."""
    if user.account_type != AccountType.INTERNAL.value or user.status != AccountStatus.ACTIVE.value:
        return []

    set_postgres_actor_context(session, actor_user_id=user.id)
    now = utc_now()
    stmt = (
        select(Organization.id)
        .join(
            OrganizationSupportGrant,
            OrganizationSupportGrant.organization_id == Organization.id,
        )
        .where(
            OrganizationSupportGrant.user_id == user.id,
            OrganizationSupportGrant.revoked_at.is_(None),
            OrganizationSupportGrant.expires_at > now,
            Organization.status == OrganizationStatus.ACTIVE.value,
        )
        .order_by(Organization.name.asc(), Organization.id.asc())
    )
    seen: set[uuid.UUID] = set()
    ordered: list[uuid.UUID] = []
    for org_id in session.scalars(stmt).all():
        if org_id not in seen:
            seen.add(org_id)
            ordered.append(org_id)
    return ordered


def resolve_ticket_in_authorized_scope(
    session: Session,
    *,
    user: User,
    ticket_id: uuid.UUID,
) -> tuple[TenantContext, Ticket]:
    """Resolve a ticket strictly within the internal user's active support grants."""
    authorized_org_ids = list_authorized_support_organization_ids(session, user=user)
    if not authorized_org_ids:
        raise RoleScopeViolationError("No active organization support grant.")

    repo = TicketRepository(session)
    for org_id in authorized_org_ids:
        set_postgres_tenant_context(session, organization_id=org_id, actor_user_id=user.id)
        tenant_ctx = resolve_tenant_context(session, user=user, organization_id=org_id)
        if tenant_ctx is None:
            continue
        ticket = repo.get_by_id_for_tenant(tenant_ctx, ticket_id)
        if ticket is not None:
            bind_tenant_context(tenant_ctx)
            return tenant_ctx, ticket

    clear_postgres_tenant_context(session)
    bind_tenant_context(None)
    raise NotFoundError("Ticket not found.")


def _to_internal_summary(ticket: Ticket) -> InternalTicketSummary:
    org_name = str(ticket.organization.name) if ticket.organization is not None else ""
    org_slug = str(ticket.organization.slug) if ticket.organization is not None else ""
    assignee_name = (
        str(ticket.assigned_engineer.display_name)
        if ticket.assigned_engineer is not None
        else None
    )
    return InternalTicketSummary(
        id=ticket.id,
        organization_id=ticket.organization_id,
        organization_name=org_name,
        organization_slug=org_slug,
        reference=ticket.reference,
        title=ticket.title,
        product_service=ticket.product_service,
        category=TicketCategory(ticket.category),
        impact=TicketImpact(ticket.impact),
        status=TicketStatus(ticket.status),
        priority=TicketPriority(ticket.priority),
        assigned_engineer_user_id=ticket.assigned_engineer_user_id,
        assigned_engineer_display_name=assignee_name,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
    )


def _to_message_read(message: TicketMessage) -> InternalTicketMessageRead:
    author_name = (
        str(message.author.display_name) if message.author is not None else "Unknown User"
    )
    return InternalTicketMessageRead(
        id=message.id,
        ticket_id=message.ticket_id,
        author_user_id=message.author_user_id,
        author_display_name=author_name,
        visibility=TicketMessageVisibility(message.visibility),
        body=message.body,
        created_at=message.created_at,
    )


def _to_activity_read(event: TicketActivityEvent) -> InternalTicketActivityRead:
    actor_name = str(event.actor.display_name) if event.actor is not None else None
    return InternalTicketActivityRead(
        id=event.id,
        ticket_id=event.ticket_id,
        actor_user_id=event.actor_user_id,
        actor_display_name=actor_name,
        event_type=TicketActivityType(event.event_type),
        visibility=TicketActivityVisibility(event.visibility),
        summary=event.summary,
        previous_value=event.previous_value,
        new_value=event.new_value,
        created_at=event.created_at,
    )


def list_internal_tickets(
    session: Session,
    *,
    user: User,
    view: WorkbenchView | None = None,
    organization_id: uuid.UUID | None = None,
    status_filter: TicketStatus | None = None,
    priority_filter: TicketPriority | None = None,
    assigned_engineer_user_id: uuid.UUID | None = None,
    unassigned_only: bool = False,
    product_service: str | None = None,
    updated_since: datetime | None = None,
    search: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> InternalTicketListResponse:
    """List tickets across the internal user's explicitly granted organizations."""
    if view == WorkbenchView.MY_QUEUE:
        # Derive personal queue identity strictly from the authenticated session.
        assigned_engineer_user_id = user.id
        unassigned_only = False
    elif view == WorkbenchView.UNASSIGNED:
        unassigned_only = True
        assigned_engineer_user_id = None
    elif view == WorkbenchView.WAITING_ON_CUSTOMER:
        status_filter = TicketStatus.WAITING_ON_CUSTOMER

    authorized_org_ids = list_authorized_support_organization_ids(session, user=user)
    if organization_id is not None:
        if organization_id not in authorized_org_ids:
            raise RoleScopeViolationError("Organization is outside authorized support scope.")
        target_org_ids: Sequence[uuid.UUID] = [organization_id]
    else:
        target_org_ids = authorized_org_ids

    if not target_org_ids:
        return InternalTicketListResponse(items=[], total=0, limit=limit, offset=offset)

    repo = TicketRepository(session)
    if len(target_org_ids) == 1:
        org_id = target_org_ids[0]
        set_postgres_tenant_context(session, organization_id=org_id, actor_user_id=user.id)
        tenant_ctx = resolve_tenant_context(session, user=user, organization_id=org_id)
        if tenant_ctx is None:
            return InternalTicketListResponse(items=[], total=0, limit=limit, offset=offset)
        items, total = repo.list_for_tenant(
            tenant_ctx,
            status_filter=status_filter,
            priority_filter=priority_filter,
            assigned_engineer_user_id=assigned_engineer_user_id,
            unassigned_only=unassigned_only,
            product_service=product_service,
            updated_since=updated_since,
            search=search,
            limit=limit,
            offset=offset,
        )
        return InternalTicketListResponse(
            items=[_to_internal_summary(ticket) for ticket in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    aggregated: list[Ticket] = []
    total_count = 0
    for org_id in target_org_ids:
        set_postgres_tenant_context(session, organization_id=org_id, actor_user_id=user.id)
        tenant_ctx = resolve_tenant_context(session, user=user, organization_id=org_id)
        if tenant_ctx is None:
            continue
        org_items, org_total = repo.list_for_tenant(
            tenant_ctx,
            status_filter=status_filter,
            priority_filter=priority_filter,
            assigned_engineer_user_id=assigned_engineer_user_id,
            unassigned_only=unassigned_only,
            product_service=product_service,
            updated_since=updated_since,
            search=search,
            limit=offset + limit,
            offset=0,
        )
        aggregated.extend(org_items)
        total_count += org_total

    ordered = repo.sort_tickets_desc(aggregated)
    paged = ordered[offset : offset + limit]
    return InternalTicketListResponse(
        items=[_to_internal_summary(ticket) for ticket in paged],
        total=total_count,
        limit=limit,
        offset=offset,
    )


def get_internal_workbench_summary(
    session: Session,
    *,
    user: User,
) -> InternalWorkbenchSummaryResponse:
    """Compute workbench queue counts strictly within active organization support grants."""
    authorized_org_ids = list_authorized_support_organization_ids(session, user=user)
    totals = {
        "my_queue_count": 0,
        "team_queue_count": 0,
        "unassigned_count": 0,
        "waiting_on_customer_count": 0,
        "recently_updated_24h_count": 0,
    }
    if not authorized_org_ids:
        return InternalWorkbenchSummaryResponse(**totals)

    repo = TicketRepository(session)
    recent_cutoff = utc_now() - timedelta(hours=24)
    for org_id in authorized_org_ids:
        set_postgres_tenant_context(session, organization_id=org_id, actor_user_id=user.id)
        tenant_ctx = resolve_tenant_context(session, user=user, organization_id=org_id)
        if tenant_ctx is None:
            continue
        org_counts = repo.count_workbench_summary_for_tenant(
            tenant_ctx,
            user_id=user.id,
            recent_cutoff=recent_cutoff,
        )
        for key, value in org_counts.items():
            totals[key] += value

    return InternalWorkbenchSummaryResponse(**totals)


def get_internal_ticket_detail(
    session: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
) -> InternalTicketDetail:
    """Build full internal ticket workspace detail with visibility-checked messages/activity."""
    repo = TicketRepository(session)
    include_internal = "support.internal_notes.read" in tenant_context.permissions
    messages = repo.list_messages_for_tenant(
        tenant_context,
        ticket.id,
        include_internal=include_internal,
        limit=100,
    )
    activity = repo.list_activity_for_tenant(
        tenant_context,
        ticket.id,
        include_internal=include_internal,
        limit=100,
    )
    customer_replies_count = sum(
        1 for msg in messages if msg.visibility == TicketMessageVisibility.CUSTOMER_REPLY.value
    )
    internal_notes_count = sum(
        1 for msg in messages if msg.visibility == TicketMessageVisibility.INTERNAL_NOTE.value
    )
    summary = _to_internal_summary(ticket)
    return InternalTicketDetail(
        **summary.model_dump(),
        description=ticket.description,
        resolved_at=ticket.resolved_at,
        customer_replies_count=customer_replies_count,
        internal_notes_count=internal_notes_count,
        messages=[_to_message_read(msg) for msg in messages],
        activity=[_to_activity_read(evt) for evt in activity],
    )


def assign_internal_ticket(
    session: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
    assigned_engineer_user_id: uuid.UUID | None,
) -> InternalTicketDetail:
    """Assign or unassign an eligible active internal engineer on the ticket."""
    previous_assignee_id = ticket.assigned_engineer_user_id
    assignee: User | None = None
    if assigned_engineer_user_id is not None:
        assignee = UserRepository(session).get_by_id(assigned_engineer_user_id)
        if (
            assignee is None
            or not assignee.is_active
            or assignee.account_type != AccountType.INTERNAL.value
        ):
            raise DomainValidationError(
                "Assigned engineer must be an active internal support account."
            )
        assignee_roles, _ = resolve_global_authorization(session, user=assignee)
        if not any(role in _ELIGIBLE_ASSIGNEE_ROLES for role in assignee_roles):
            raise DomainValidationError(
                "Target internal user does not hold an eligible support role."
            )
        ticket.assigned_engineer_user_id = assignee.id
        event_type = (
            TicketActivityType.TICKET_ASSIGNED
            if previous_assignee_id is None
            else TicketActivityType.TICKET_REASSIGNED
        )
        summary = f"Assigned ticket to {assignee.display_name}."
    else:
        ticket.assigned_engineer_user_id = None
        event_type = TicketActivityType.TICKET_REASSIGNED
        summary = "Cleared ticket assignment."

    ticket.updated_at = utc_now()
    repo = TicketRepository(session)
    activity = repo.add_activity(
        tenant_context,
        ticket_id=ticket.id,
        actor_user_id=tenant_context.actor_user_id,
        event_type=event_type,
        visibility=TicketActivityVisibility.INTERNAL_ONLY,
        summary=summary,
        previous_value=str(previous_assignee_id) if previous_assignee_id else None,
        new_value=str(assigned_engineer_user_id) if assigned_engineer_user_id else None,
    )
    emit_ticket_assigned(
        session,
        ticket=ticket,
        assignee=assignee,
        assignment_seq=str(activity.id),
    )
    session.commit()
    session.expire(ticket)
    refreshed = repo.get_by_id_for_tenant(tenant_context, ticket.id)
    if refreshed is None:
        raise NotFoundError("Ticket not found.")
    return get_internal_ticket_detail(session, tenant_context=tenant_context, ticket=refreshed)


def transition_internal_ticket_status(
    session: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
    new_status: TicketStatus,
) -> InternalTicketDetail:
    """Validate and apply an explicit workflow status transition."""
    current_status = TicketStatus(ticket.status)
    if new_status == current_status:
        raise DomainValidationError(f"Ticket is already in status '{current_status.value}'.")

    allowed_targets = ALLOWED_STATUS_TRANSITIONS.get(current_status, frozenset())
    if new_status not in allowed_targets:
        raise DomainValidationError(
            f"Transition from '{current_status.value}' to '{new_status.value}' is not permitted."
        )

    if (
        current_status == TicketStatus.CLOSED
        and new_status == TicketStatus.OPEN
        and tenant_context.effective_role_key != RoleKey.SUPPORT_MANAGER
    ):
        raise RoleScopeViolationError(
            "Reopening a closed ticket requires Support Manager authorization."
        )

    now = utc_now()
    ticket.status = new_status.value
    ticket.updated_at = now
    if new_status == TicketStatus.RESOLVED:
        ticket.resolved_at = now
    elif (
        current_status in (TicketStatus.RESOLVED, TicketStatus.CLOSED)
        and new_status == TicketStatus.OPEN
    ):
        ticket.resolved_at = None

    repo = TicketRepository(session)
    repo.add_activity(
        tenant_context,
        ticket_id=ticket.id,
        actor_user_id=tenant_context.actor_user_id,
        event_type=TicketActivityType.STATUS_CHANGED,
        visibility=TicketActivityVisibility.CUSTOMER_VISIBLE,
        summary=f"Status changed from {current_status.value} to {new_status.value}.",
        previous_value=current_status.value,
        new_value=new_status.value,
    )
    repo.add_customer_event(
        tenant_context,
        ticket_id=ticket.id,
        actor_user_id=tenant_context.actor_user_id,
        event_type=CustomerTicketEventType.STATUS_CHANGED,
        summary=f"Status updated to {new_status.value}.",
    )

    if new_status == TicketStatus.RESOLVED:
        repo.add_activity(
            tenant_context,
            ticket_id=ticket.id,
            actor_user_id=tenant_context.actor_user_id,
            event_type=TicketActivityType.TICKET_RESOLVED,
            visibility=TicketActivityVisibility.CUSTOMER_VISIBLE,
            summary="Ticket marked resolved.",
            previous_value=current_status.value,
            new_value=new_status.value,
        )
    elif new_status == TicketStatus.CLOSED:
        repo.add_activity(
            tenant_context,
            ticket_id=ticket.id,
            actor_user_id=tenant_context.actor_user_id,
            event_type=TicketActivityType.TICKET_CLOSED,
            visibility=TicketActivityVisibility.CUSTOMER_VISIBLE,
            summary="Ticket closed.",
            previous_value=current_status.value,
            new_value=new_status.value,
        )
    elif (
        current_status in (TicketStatus.RESOLVED, TicketStatus.CLOSED)
        and new_status == TicketStatus.OPEN
    ):
        repo.add_activity(
            tenant_context,
            ticket_id=ticket.id,
            actor_user_id=tenant_context.actor_user_id,
            event_type=TicketActivityType.TICKET_REOPENED,
            visibility=TicketActivityVisibility.CUSTOMER_VISIBLE,
            summary="Ticket reopened.",
            previous_value=current_status.value,
            new_value=new_status.value,
        )

    handle_ticket_status_change(
        session,
        ticket=ticket,
        old_status=current_status.value,
        new_status=new_status.value,
        actor_user_id=tenant_context.actor_user_id,
    )
    emit_ticket_status_changed(
        session,
        ticket=ticket,
        new_status=new_status,
        transition_seq=now.isoformat(),
    )
    session.commit()
    session.expire(ticket)
    refreshed = repo.get_by_id_for_tenant(tenant_context, ticket.id)
    if refreshed is None:
        raise NotFoundError("Ticket not found.")
    return get_internal_ticket_detail(session, tenant_context=tenant_context, ticket=refreshed)


def update_internal_ticket_priority(
    session: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
    new_priority: TicketPriority,
) -> InternalTicketDetail:
    """Update internal triage priority and record an internal activity event."""
    previous_priority = TicketPriority(ticket.priority)
    if previous_priority == new_priority:
        raise DomainValidationError(f"Ticket priority is already '{new_priority.value}'.")

    ticket.priority = new_priority.value
    ticket.updated_at = utc_now()

    repo = TicketRepository(session)
    repo.add_activity(
        tenant_context,
        ticket_id=ticket.id,
        actor_user_id=tenant_context.actor_user_id,
        event_type=TicketActivityType.PRIORITY_CHANGED,
        visibility=TicketActivityVisibility.INTERNAL_ONLY,
        summary=f"Priority changed from {previous_priority.value} to {new_priority.value}.",
        previous_value=previous_priority.value,
        new_value=new_priority.value,
    )
    handle_ticket_priority_change(
        session,
        ticket=ticket,
        old_priority=previous_priority.value,
        new_priority=new_priority.value,
        actor_user_id=tenant_context.actor_user_id,
    )
    session.commit()
    session.expire(ticket)
    refreshed = repo.get_by_id_for_tenant(tenant_context, ticket.id)
    if refreshed is None:
        raise NotFoundError("Ticket not found.")
    return get_internal_ticket_detail(session, tenant_context=tenant_context, ticket=refreshed)


def add_internal_ticket_message(
    session: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
    payload: InternalTicketMessageCreateRequest,
) -> InternalTicketMessageRead:
    """Add an internal note or customer-visible reply with explicit visibility checks."""
    if payload.visibility == TicketMessageVisibility.INTERNAL_NOTE:
        if "support.internal_notes.read" not in tenant_context.permissions:
            raise RoleScopeViolationError("Missing permission to record internal notes.")
        activity_type = TicketActivityType.INTERNAL_NOTE_ADDED
        activity_visibility = TicketActivityVisibility.INTERNAL_ONLY
        summary = "Internal engineering note added."
    else:
        activity_type = TicketActivityType.CUSTOMER_REPLY_ADDED
        activity_visibility = TicketActivityVisibility.CUSTOMER_VISIBLE
        summary = "Customer-visible support reply added."

    repo = TicketRepository(session)
    message = repo.add_message(
        tenant_context,
        ticket_id=ticket.id,
        author_user_id=tenant_context.actor_user_id,
        visibility=payload.visibility,
        body=payload.body,
    )
    ticket.updated_at = utc_now()
    repo.add_activity(
        tenant_context,
        ticket_id=ticket.id,
        actor_user_id=tenant_context.actor_user_id,
        event_type=activity_type,
        visibility=activity_visibility,
        summary=summary,
    )
    if payload.visibility == TicketMessageVisibility.CUSTOMER_REPLY:
        actor_user = session.get(User, tenant_context.actor_user_id)
        if actor_user is not None:
            handle_internal_public_reply(
                session, ticket=ticket, message=message, actor=actor_user
            )
    emit_ticket_message_added(
        session,
        ticket=ticket,
        message=message,
        visibility=payload.visibility,
    )
    session.commit()

    messages = repo.list_messages_for_tenant(tenant_context, ticket.id, include_internal=True)
    created = next((m for m in messages if m.id == message.id), message)
    return _to_message_read(created)


def list_internal_ticket_activity(
    session: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
) -> InternalTicketActivityListResponse:
    """List authorized activity timeline events for a single ticket."""
    repo = TicketRepository(session)
    include_internal = "support.internal_notes.read" in tenant_context.permissions
    events = repo.list_activity_for_tenant(
        tenant_context,
        ticket.id,
        include_internal=include_internal,
    )
    return InternalTicketActivityListResponse(
        items=[_to_activity_read(evt) for evt in events]
    )


def list_eligible_assignees(session: Session) -> list[InternalAssigneeSummary]:
    """Return active internal support personnel eligible for ticket assignment."""
    stmt = (
        select(User, Role.key)
        .join(UserGlobalRole, UserGlobalRole.user_id == User.id)
        .join(Role, Role.id == UserGlobalRole.role_id)
        .where(
            User.account_type == AccountType.INTERNAL.value,
            User.status == AccountStatus.ACTIVE.value,
            Role.key.in_([role.value for role in _ELIGIBLE_ASSIGNEE_ROLES]),
        )
        .order_by(User.display_name.asc(), User.id.asc())
    )
    by_user: dict[uuid.UUID, InternalAssigneeSummary] = {}
    for user, role_key in session.execute(stmt).all():
        entry = by_user.get(user.id)
        if entry is None:
            by_user[user.id] = InternalAssigneeSummary(
                id=user.id,
                display_name=user.display_name,
                role_keys=[RoleKey(role_key)],
            )
        else:
            rk = RoleKey(role_key)
            if rk not in entry.role_keys:
                entry.role_keys.append(rk)
    return list(by_user.values())
