"""Tenant-scoped repository operations for customer and internal support tickets."""

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import joinedload

from app.models.enums import (
    CustomerTicketEventType,
    TicketActivityType,
    TicketActivityVisibility,
    TicketCategory,
    TicketImpact,
    TicketMessageVisibility,
    TicketPriority,
    TicketStatus,
)
from app.models.ticket import (
    CustomerTicketEvent,
    Ticket,
    TicketActivityEvent,
    TicketMessage,
)
from app.repositories.tenancy import TenantScopedRepository
from app.tenancy.models import TenantContext


class TicketRepository(TenantScopedRepository):
    """Explicit organization-scoped persistence operations for tickets."""

    def create(
        self,
        tenant_context: TenantContext,
        *,
        reference: str,
        title: str,
        description: str,
        product_service: str,
        category: TicketCategory,
        impact: TicketImpact,
        created_by_user_id: uuid.UUID,
    ) -> Ticket:
        """Persist a new customer ticket and initial lifecycle events within the tenant."""
        tenant_id = self.require_tenant_id(tenant_context)
        ticket = Ticket(
            organization_id=tenant_id,
            reference=reference,
            title=title,
            description=description,
            product_service=product_service,
            category=category.value,
            impact=impact.value,
            status=TicketStatus.NEW.value,
            priority=TicketPriority.NORMAL.value,
            created_by_user_id=created_by_user_id,
        )
        self._session.add(ticket)
        self._session.flush()

        customer_event = CustomerTicketEvent(
            organization_id=tenant_id,
            ticket_id=ticket.id,
            actor_user_id=created_by_user_id,
            event_type=CustomerTicketEventType.TICKET_CREATED.value,
            summary="Ticket submitted via customer portal.",
        )
        activity_event = TicketActivityEvent(
            organization_id=tenant_id,
            ticket_id=ticket.id,
            actor_user_id=created_by_user_id,
            event_type=TicketActivityType.TICKET_CREATED.value,
            visibility=TicketActivityVisibility.CUSTOMER_VISIBLE.value,
            summary="Ticket submitted via customer portal.",
            new_value=TicketStatus.NEW.value,
        )
        self._session.add(customer_event)
        self._session.add(activity_event)
        self._session.flush()
        return ticket

    def list_for_tenant(
        self,
        tenant_context: TenantContext,
        *,
        status_filter: TicketStatus | None = None,
        priority_filter: TicketPriority | None = None,
        assigned_engineer_user_id: uuid.UUID | None = None,
        unassigned_only: bool = False,
        product_service: str | None = None,
        updated_since: datetime | None = None,
        search: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Ticket], int]:
        """List tickets strictly scoped to the verified TenantContext."""
        tenant_id = self.require_tenant_id(tenant_context)
        filters = [Ticket.organization_id == tenant_id]
        if status_filter is not None:
            filters.append(Ticket.status == status_filter.value)
        if priority_filter is not None:
            filters.append(Ticket.priority == priority_filter.value)
        if unassigned_only:
            filters.append(Ticket.assigned_engineer_user_id.is_(None))
        elif assigned_engineer_user_id is not None:
            filters.append(Ticket.assigned_engineer_user_id == assigned_engineer_user_id)
        if product_service and product_service.strip():
            filters.append(Ticket.product_service.ilike(f"%{product_service.strip()}%"))
        if updated_since is not None:
            filters.append(Ticket.updated_at >= updated_since)
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    Ticket.reference.ilike(pattern),
                    Ticket.title.ilike(pattern),
                    Ticket.product_service.ilike(pattern),
                )
            )

        total_stmt = select(func.count()).select_from(Ticket).where(*filters)
        total = int(self._session.scalar(total_stmt) or 0)

        items_stmt = (
            select(Ticket)
            .options(
                joinedload(Ticket.organization),
                joinedload(Ticket.assigned_engineer),
            )
            .where(*filters)
            .order_by(Ticket.updated_at.desc(), Ticket.created_at.desc(), Ticket.id.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self._session.scalars(items_stmt).all())
        return items, total

    def count_workbench_summary_for_tenant(
        self,
        tenant_context: TenantContext,
        *,
        user_id: uuid.UUID,
        recent_cutoff: datetime,
    ) -> dict[str, int]:
        """Compute bounded workbench counts within one verified TenantContext."""
        tenant_id = self.require_tenant_id(tenant_context)
        base = Ticket.organization_id == tenant_id
        team_count = int(
            self._session.scalar(select(func.count()).select_from(Ticket).where(base)) or 0
        )
        my_count = int(
            self._session.scalar(
                select(func.count())
                .select_from(Ticket)
                .where(base, Ticket.assigned_engineer_user_id == user_id)
            )
            or 0
        )
        unassigned_count = int(
            self._session.scalar(
                select(func.count())
                .select_from(Ticket)
                .where(base, Ticket.assigned_engineer_user_id.is_(None))
            )
            or 0
        )
        waiting_count = int(
            self._session.scalar(
                select(func.count())
                .select_from(Ticket)
                .where(base, Ticket.status == TicketStatus.WAITING_ON_CUSTOMER.value)
            )
            or 0
        )
        recent_count = int(
            self._session.scalar(
                select(func.count())
                .select_from(Ticket)
                .where(base, Ticket.updated_at >= recent_cutoff)
            )
            or 0
        )
        return {
            "my_queue_count": my_count,
            "team_queue_count": team_count,
            "unassigned_count": unassigned_count,
            "waiting_on_customer_count": waiting_count,
            "recently_updated_24h_count": recent_count,
        }

    def get_by_id_for_tenant(
        self,
        tenant_context: TenantContext,
        ticket_id: uuid.UUID,
    ) -> Ticket | None:
        """Fetch one ticket strictly scoped to the verified TenantContext."""
        tenant_id = self.require_tenant_id(tenant_context)
        stmt = (
            select(Ticket)
            .options(
                joinedload(Ticket.organization),
                joinedload(Ticket.assigned_engineer),
            )
            .where(
                Ticket.organization_id == tenant_id,
                Ticket.id == ticket_id,
            )
        )
        return self._session.scalar(stmt)

    def list_messages_for_tenant(
        self,
        tenant_context: TenantContext,
        ticket_id: uuid.UUID,
        *,
        include_internal: bool,
        limit: int = 100,
    ) -> list[TicketMessage]:
        """List messages for a ticket with strict visibility enforcement."""
        tenant_id = self.require_tenant_id(tenant_context)
        filters = [
            TicketMessage.organization_id == tenant_id,
            TicketMessage.ticket_id == ticket_id,
        ]
        if not include_internal:
            filters.append(
                TicketMessage.visibility == TicketMessageVisibility.CUSTOMER_REPLY.value
            )
        stmt = (
            select(TicketMessage)
            .options(joinedload(TicketMessage.author))
            .where(*filters)
            .order_by(TicketMessage.created_at.asc(), TicketMessage.id.asc())
            .limit(limit)
        )
        return list(self._session.scalars(stmt).all())

    def list_activity_for_tenant(
        self,
        tenant_context: TenantContext,
        ticket_id: uuid.UUID,
        *,
        include_internal: bool,
        limit: int = 100,
    ) -> list[TicketActivityEvent]:
        """List append-only activity events with strict visibility enforcement."""
        tenant_id = self.require_tenant_id(tenant_context)
        filters = [
            TicketActivityEvent.organization_id == tenant_id,
            TicketActivityEvent.ticket_id == ticket_id,
        ]
        if not include_internal:
            filters.append(
                TicketActivityEvent.visibility
                == TicketActivityVisibility.CUSTOMER_VISIBLE.value
            )
        stmt = (
            select(TicketActivityEvent)
            .options(joinedload(TicketActivityEvent.actor))
            .where(*filters)
            .order_by(TicketActivityEvent.created_at.asc(), TicketActivityEvent.id.asc())
            .limit(limit)
        )
        return list(self._session.scalars(stmt).all())

    def add_message(
        self,
        tenant_context: TenantContext,
        *,
        ticket_id: uuid.UUID,
        author_user_id: uuid.UUID,
        visibility: TicketMessageVisibility,
        body: str,
    ) -> TicketMessage:
        """Persist a new message scoped to the verified tenant."""
        tenant_id = self.require_tenant_id(tenant_context)
        message = TicketMessage(
            organization_id=tenant_id,
            ticket_id=ticket_id,
            author_user_id=author_user_id,
            visibility=visibility.value,
            body=body,
        )
        self._session.add(message)
        self._session.flush()
        return message

    def add_activity(
        self,
        tenant_context: TenantContext,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
        event_type: TicketActivityType,
        visibility: TicketActivityVisibility,
        summary: str,
        previous_value: str | None = None,
        new_value: str | None = None,
    ) -> TicketActivityEvent:
        """Append an immutable workflow activity event scoped to the verified tenant."""
        tenant_id = self.require_tenant_id(tenant_context)
        event = TicketActivityEvent(
            organization_id=tenant_id,
            ticket_id=ticket_id,
            actor_user_id=actor_user_id,
            event_type=event_type.value,
            visibility=visibility.value,
            summary=summary,
            previous_value=previous_value,
            new_value=new_value,
        )
        self._session.add(event)
        self._session.flush()
        return event

    def add_customer_event(
        self,
        tenant_context: TenantContext,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
        event_type: CustomerTicketEventType,
        summary: str,
    ) -> CustomerTicketEvent:
        """Append a customer-visible lifecycle event scoped to the verified tenant."""
        tenant_id = self.require_tenant_id(tenant_context)
        event = CustomerTicketEvent(
            organization_id=tenant_id,
            ticket_id=ticket_id,
            actor_user_id=actor_user_id,
            event_type=event_type.value,
            summary=summary,
        )
        self._session.add(event)
        self._session.flush()
        return event

    @staticmethod
    def sort_tickets_desc(tickets: Sequence[Ticket]) -> list[Ticket]:
        """Deterministic descending ordering across multi-org ticket aggregations."""
        return sorted(
            tickets,
            key=lambda item: (item.updated_at, item.created_at, str(item.id)),
            reverse=True,
        )
