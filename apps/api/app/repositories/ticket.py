"""Tenant-scoped repository operations for customer support tickets."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.models.enums import (
    CustomerTicketEventType,
    TicketCategory,
    TicketImpact,
    TicketStatus,
)
from app.models.ticket import CustomerTicketEvent, Ticket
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
        """Persist a new customer ticket and initial lifecycle event within the tenant."""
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
            created_by_user_id=created_by_user_id,
        )
        self._session.add(ticket)
        self._session.flush()

        event = CustomerTicketEvent(
            organization_id=tenant_id,
            ticket_id=ticket.id,
            actor_user_id=created_by_user_id,
            event_type=CustomerTicketEventType.TICKET_CREATED.value,
            summary="Ticket submitted via customer portal.",
        )
        self._session.add(event)
        self._session.flush()
        return ticket

    def list_for_tenant(
        self,
        tenant_context: TenantContext,
        *,
        status_filter: TicketStatus | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Ticket], int]:
        """List tickets strictly scoped to the verified TenantContext."""
        tenant_id = self.require_tenant_id(tenant_context)
        filters = [Ticket.organization_id == tenant_id]
        if status_filter is not None:
            filters.append(Ticket.status == status_filter.value)

        total_stmt = select(func.count()).select_from(Ticket).where(*filters)
        total = int(self._session.scalar(total_stmt) or 0)

        items_stmt = (
            select(Ticket)
            .where(*filters)
            .order_by(Ticket.created_at.desc(), Ticket.id.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self._session.scalars(items_stmt).all())
        return items, total

    def get_by_id_for_tenant(
        self,
        tenant_context: TenantContext,
        ticket_id: uuid.UUID,
    ) -> Ticket | None:
        """Fetch one ticket strictly scoped to the verified TenantContext."""
        tenant_id = self.require_tenant_id(tenant_context)
        stmt = (
            select(Ticket)
            .options(joinedload(Ticket.assigned_engineer))
            .where(
                Ticket.organization_id == tenant_id,
                Ticket.id == ticket_id,
            )
        )
        return self._session.scalar(stmt)
