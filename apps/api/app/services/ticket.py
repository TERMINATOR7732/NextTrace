"""Customer-facing support ticket service layer."""

import secrets
import uuid

from sqlalchemy.orm import Session

from app.core.domain_errors import NotFoundError
from app.models.enums import (
    AccountStatus,
    AccountType,
    TicketCategory,
    TicketImpact,
    TicketStatus,
)
from app.models.ticket import Ticket, TicketMessage
from app.repositories.ticket import TicketRepository
from app.schemas.ticket import (
    CustomerTicketDetail,
    CustomerTicketListResponse,
    CustomerTicketReplyRead,
    CustomerTicketSummary,
    TicketCreateRequest,
)
from app.services.notification import emit_ticket_created
from app.services.sla_engine import apply_sla_to_ticket
from app.tenancy.models import TenantContext


def _generate_ticket_reference() -> str:
    """Generate a non-sequential, collision-resistant customer ticket reference."""
    return f"NT-{secrets.token_hex(5).upper()}"


def _resolve_assigned_engineer_display_name(ticket: Ticket) -> str | None:
    """Expose only an active internal engineer's display name to customers."""
    engineer = ticket.assigned_engineer
    if engineer is None:
        return None
    if (
        engineer.account_type != AccountType.INTERNAL.value
        or engineer.status != AccountStatus.ACTIVE.value
    ):
        return None
    return str(engineer.display_name)


def to_customer_ticket_summary(ticket: Ticket) -> CustomerTicketSummary:
    """Map Ticket ORM entity to customer-safe summary schema."""
    return CustomerTicketSummary(
        id=ticket.id,
        organization_id=ticket.organization_id,
        reference=ticket.reference,
        title=ticket.title,
        product_service=ticket.product_service,
        category=TicketCategory(ticket.category),
        impact=TicketImpact(ticket.impact),
        status=TicketStatus(ticket.status),
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
    )


def _to_customer_reply_read(message: TicketMessage) -> CustomerTicketReplyRead:
    author_name = (
        str(message.author.display_name)
        if message.author is not None
        else "NextTrace Support"
    )
    return CustomerTicketReplyRead(
        id=message.id,
        author_display_name=author_name,
        body=message.body,
        created_at=message.created_at,
    )


def to_customer_ticket_detail(
    ticket: Ticket,
    *,
    customer_replies: list[TicketMessage] | None = None,
) -> CustomerTicketDetail:
    """Map Ticket ORM entity to customer-safe detail schema."""
    return CustomerTicketDetail(
        id=ticket.id,
        organization_id=ticket.organization_id,
        reference=ticket.reference,
        title=ticket.title,
        product_service=ticket.product_service,
        category=TicketCategory(ticket.category),
        impact=TicketImpact(ticket.impact),
        status=TicketStatus(ticket.status),
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
        description=ticket.description,
        assigned_engineer_display_name=_resolve_assigned_engineer_display_name(ticket),
        resolved_at=ticket.resolved_at,
        customer_replies=[
            _to_customer_reply_read(msg) for msg in (customer_replies or [])
        ],
    )


def create_customer_ticket(
    session: Session,
    *,
    tenant_context: TenantContext,
    payload: TicketCreateRequest,
) -> CustomerTicketDetail:
    """Create a new ticket in the verified tenant with server-enforced defaults."""
    repo = TicketRepository(session)
    ticket = repo.create(
        tenant_context,
        reference=_generate_ticket_reference(),
        title=payload.title,
        description=payload.description,
        product_service=payload.product_service,
        category=payload.category,
        impact=payload.impact,
        created_by_user_id=tenant_context.actor_user_id,
    )
    apply_sla_to_ticket(session, ticket=ticket, actor_user_id=tenant_context.actor_user_id)
    emit_ticket_created(session, ticket=ticket)
    session.flush()
    session.refresh(ticket)
    detail = to_customer_ticket_detail(ticket)
    session.commit()
    return detail


def list_customer_tickets(
    session: Session,
    *,
    tenant_context: TenantContext,
    status_filter: TicketStatus | None = None,
    limit: int = 20,
    offset: int = 0,
) -> CustomerTicketListResponse:
    """Return a paginated, deterministically ordered list of customer tickets."""
    repo = TicketRepository(session)
    tickets, total = repo.list_for_tenant(
        tenant_context,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )
    return CustomerTicketListResponse(
        items=[to_customer_ticket_summary(ticket) for ticket in tickets],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_customer_ticket_detail(
    session: Session,
    *,
    tenant_context: TenantContext,
    ticket_id: uuid.UUID,
) -> CustomerTicketDetail:
    """Fetch customer-safe detail for one ticket in the verified tenant."""
    repo = TicketRepository(session)
    ticket = repo.get_by_id_for_tenant(tenant_context, ticket_id)
    if ticket is None:
        raise NotFoundError("Ticket not found.")
    replies = repo.list_messages_for_tenant(
        tenant_context,
        ticket_id,
        include_internal=False,
    )
    return to_customer_ticket_detail(ticket, customer_replies=replies)
