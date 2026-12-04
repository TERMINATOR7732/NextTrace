"""Tenant-scoped repository operations for internal investigation evidence and timelines."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.models.enums import (
    EvidenceCategory,
    EvidenceClassification,
    EvidenceVisibility,
    TicketActivityVisibility,
)
from app.models.ticket import InvestigationEvidence, TicketActivityEvent
from app.repositories.tenancy import TenantScopedRepository
from app.tenancy.models import TenantContext


class EvidenceRepository(TenantScopedRepository):
    """Explicit organization-scoped persistence operations for investigation evidence."""

    def create(
        self,
        tenant_context: TenantContext,
        *,
        ticket_id: uuid.UUID,
        created_by_user_id: uuid.UUID,
        category: EvidenceCategory,
        classification: EvidenceClassification,
        title: str,
        description: str,
        content: str,
        source_reference: str | None = None,
        metadata_json: dict[str, str | int | float | bool] | None = None,
    ) -> InvestigationEvidence:
        """Persist a new internal-only evidence record scoped to the verified tenant."""
        tenant_id = self.require_tenant_id(tenant_context)
        record = InvestigationEvidence(
            organization_id=tenant_id,
            ticket_id=ticket_id,
            created_by_user_id=created_by_user_id,
            category=category.value,
            classification=classification.value,
            visibility=EvidenceVisibility.INTERNAL_ONLY.value,
            title=title,
            description=description,
            content=content,
            source_reference=source_reference,
            metadata_json=metadata_json,
        )
        self._session.add(record)
        self._session.flush()
        return record

    def list_for_ticket(
        self,
        tenant_context: TenantContext,
        ticket_id: uuid.UUID,
        *,
        category: EvidenceCategory | None = None,
        classification: EvidenceClassification | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[InvestigationEvidence], int]:
        """List evidence for a single ticket strictly scoped to the verified tenant."""
        tenant_id = self.require_tenant_id(tenant_context)
        filters = [
            InvestigationEvidence.organization_id == tenant_id,
            InvestigationEvidence.ticket_id == ticket_id,
        ]
        if category is not None:
            filters.append(InvestigationEvidence.category == category.value)
        if classification is not None:
            filters.append(InvestigationEvidence.classification == classification.value)

        total_stmt = select(func.count()).select_from(InvestigationEvidence).where(*filters)
        total = int(self._session.scalar(total_stmt) or 0)

        items_stmt = (
            select(InvestigationEvidence)
            .options(
                joinedload(InvestigationEvidence.created_by),
                joinedload(InvestigationEvidence.updated_by),
            )
            .where(*filters)
            .order_by(
                InvestigationEvidence.created_at.asc(),
                InvestigationEvidence.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        )
        items = list(self._session.scalars(items_stmt).all())
        return items, total

    def get_by_id_for_ticket(
        self,
        tenant_context: TenantContext,
        *,
        ticket_id: uuid.UUID,
        evidence_id: uuid.UUID,
    ) -> InvestigationEvidence | None:
        """Fetch a single evidence record strictly scoped by tenant AND ticket_id."""
        tenant_id = self.require_tenant_id(tenant_context)
        stmt = (
            select(InvestigationEvidence)
            .options(
                joinedload(InvestigationEvidence.created_by),
                joinedload(InvestigationEvidence.updated_by),
            )
            .where(
                InvestigationEvidence.organization_id == tenant_id,
                InvestigationEvidence.ticket_id == ticket_id,
                InvestigationEvidence.id == evidence_id,
            )
        )
        return self._session.scalar(stmt)

    def list_timeline_for_ticket(
        self,
        tenant_context: TenantContext,
        ticket_id: uuid.UUID,
        *,
        include_internal: bool,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[TicketActivityEvent], int]:
        """List paginated chronological timeline events with deterministic ordering."""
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

        total_stmt = select(func.count()).select_from(TicketActivityEvent).where(*filters)
        total = int(self._session.scalar(total_stmt) or 0)

        items_stmt = (
            select(TicketActivityEvent)
            .options(joinedload(TicketActivityEvent.actor))
            .where(*filters)
            .order_by(
                TicketActivityEvent.created_at.asc(),
                TicketActivityEvent.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        )
        items = list(self._session.scalars(items_stmt).all())
        return items, total
