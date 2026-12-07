"""Internal investigation evidence and unified timeline service layer."""

import uuid

from sqlalchemy.orm import Session

from app.core.domain_errors import NotFoundError
from app.core.logging import redact_sensitive_text
from app.models.enums import (
    EvidenceCategory,
    EvidenceClassification,
    EvidenceVisibility,
    TicketActivityType,
    TicketActivityVisibility,
)
from app.models.mixins import utc_now
from app.models.ticket import InvestigationEvidence, Ticket, TicketActivityEvent
from app.repositories.evidence import EvidenceRepository
from app.repositories.ticket import TicketRepository
from app.schemas.evidence import (
    EvidenceCreateRequest,
    EvidenceListResponse,
    EvidenceRead,
    EvidenceUpdateRequest,
    MetadataValue,
    TimelineEventRead,
    TimelineListResponse,
)
from app.tenancy.models import TenantContext


def _redact_metadata(
    metadata: dict[str, MetadataValue] | None,
) -> dict[str, MetadataValue] | None:
    if metadata is None:
        return None
    return {
        key: redact_sensitive_text(val) if isinstance(val, str) else val
        for key, val in metadata.items()
    }


def _to_evidence_read(record: InvestigationEvidence) -> EvidenceRead:
    created_by_name = (
        str(record.created_by.display_name)
        if record.created_by is not None
        else "Unknown User"
    )
    updated_by_name = (
        str(record.updated_by.display_name) if record.updated_by is not None else None
    )
    return EvidenceRead(
        id=record.id,
        organization_id=record.organization_id,
        ticket_id=record.ticket_id,
        category=EvidenceCategory(record.category),
        classification=EvidenceClassification(record.classification),
        visibility=EvidenceVisibility(record.visibility),
        title=record.title,
        description=record.description,
        content=record.content,
        source_reference=record.source_reference,
        metadata=record.metadata_json,
        created_by_user_id=record.created_by_user_id,
        created_by_display_name=created_by_name,
        updated_by_user_id=record.updated_by_user_id,
        updated_by_display_name=updated_by_name,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _to_timeline_event(event: TicketActivityEvent) -> TimelineEventRead:
    actor_name = str(event.actor.display_name) if event.actor is not None else None
    return TimelineEventRead(
        id=event.id,
        ticket_id=event.ticket_id,
        event_type=TicketActivityType(event.event_type),
        visibility=TicketActivityVisibility(event.visibility),
        actor_user_id=event.actor_user_id,
        actor_display_name=actor_name,
        is_system_event=event.actor_user_id is None,
        summary=event.summary,
        previous_value=event.previous_value,
        new_value=event.new_value,
        created_at=event.created_at,
    )


def list_ticket_evidence(
    session: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
    category: EvidenceCategory | None = None,
    classification: EvidenceClassification | None = None,
    limit: int = 50,
    offset: int = 0,
) -> EvidenceListResponse:
    """List paginated investigation evidence strictly scoped to the ticket and tenant."""
    repo = EvidenceRepository(session)
    items, total = repo.list_for_ticket(
        tenant_context,
        ticket.id,
        category=category,
        classification=classification,
        limit=limit,
        offset=offset,
    )
    return EvidenceListResponse(
        items=[_to_evidence_read(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_ticket_evidence_detail(
    session: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
    evidence_id: uuid.UUID,
) -> EvidenceRead:
    """Fetch a single evidence record strictly belonging to the ticket and tenant."""
    repo = EvidenceRepository(session)
    record = repo.get_by_id_for_ticket(
        tenant_context,
        ticket_id=ticket.id,
        evidence_id=evidence_id,
    )
    if record is None:
        raise NotFoundError("Evidence not found.")
    return _to_evidence_read(record)


def create_ticket_evidence(
    session: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
    payload: EvidenceCreateRequest,
) -> EvidenceRead:
    """Create redacted internal-only evidence and append an internal audit event."""
    safe_title = redact_sensitive_text(payload.title)
    safe_description = redact_sensitive_text(payload.description)
    safe_content = redact_sensitive_text(payload.content)
    safe_source_ref = (
        redact_sensitive_text(payload.source_reference)
        if payload.source_reference is not None
        else None
    )
    safe_metadata = _redact_metadata(payload.metadata)

    ev_repo = EvidenceRepository(session)
    record = ev_repo.create(
        tenant_context,
        ticket_id=ticket.id,
        created_by_user_id=tenant_context.actor_user_id,
        category=payload.category,
        classification=payload.classification,
        title=safe_title,
        description=safe_description,
        content=safe_content,
        source_reference=safe_source_ref,
        metadata_json=safe_metadata,
    )

    ticket.updated_at = utc_now()
    TicketRepository(session).add_activity(
        tenant_context,
        ticket_id=ticket.id,
        actor_user_id=tenant_context.actor_user_id,
        event_type=TicketActivityType.EVIDENCE_ADDED,
        visibility=TicketActivityVisibility.INTERNAL_ONLY,
        summary=f"Evidence added ({payload.category.value}): {safe_title[:120]}",
        new_value=payload.classification.value,
    )
    session.flush()
    refreshed = ev_repo.get_by_id_for_ticket(
        tenant_context,
        ticket_id=ticket.id,
        evidence_id=record.id,
    )
    if refreshed is None:
        raise NotFoundError("Evidence not found.")
    result = _to_evidence_read(refreshed)
    session.commit()
    return result


def update_ticket_evidence(
    session: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
    evidence_id: uuid.UUID,
    payload: EvidenceUpdateRequest,
) -> EvidenceRead:
    """Update redacted internal-only evidence and record an immutable audit event."""
    ev_repo = EvidenceRepository(session)
    record = ev_repo.get_by_id_for_ticket(
        tenant_context,
        ticket_id=ticket.id,
        evidence_id=evidence_id,
    )
    if record is None:
        raise NotFoundError("Evidence not found.")

    previous_classification = record.classification
    if payload.category is not None:
        record.category = payload.category.value
    if payload.classification is not None:
        record.classification = payload.classification.value
    if payload.title is not None:
        record.title = redact_sensitive_text(payload.title)
    if payload.description is not None:
        record.description = redact_sensitive_text(payload.description)
    if payload.content is not None:
        record.content = redact_sensitive_text(payload.content)
    if "source_reference" in payload.model_fields_set:
        record.source_reference = (
            redact_sensitive_text(payload.source_reference)
            if payload.source_reference is not None
            else None
        )
    if "metadata" in payload.model_fields_set:
        record.metadata_json = _redact_metadata(payload.metadata)

    now = utc_now()
    record.updated_by_user_id = tenant_context.actor_user_id
    record.updated_at = now
    ticket.updated_at = now

    TicketRepository(session).add_activity(
        tenant_context,
        ticket_id=ticket.id,
        actor_user_id=tenant_context.actor_user_id,
        event_type=TicketActivityType.EVIDENCE_UPDATED,
        visibility=TicketActivityVisibility.INTERNAL_ONLY,
        summary=f"Evidence updated: {record.title[:120]}",
        previous_value=previous_classification,
        new_value=record.classification,
    )
    session.flush()
    session.expire(record)
    refreshed = ev_repo.get_by_id_for_ticket(
        tenant_context,
        ticket_id=ticket.id,
        evidence_id=record.id,
    )
    if refreshed is None:
        raise NotFoundError("Evidence not found.")
    result = _to_evidence_read(refreshed)
    session.commit()
    return result


def get_unified_investigation_timeline(
    session: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
    limit: int = 50,
    offset: int = 0,
) -> TimelineListResponse:
    """Return paginated chronological investigation timeline for internal engineers."""
    ev_repo = EvidenceRepository(session)
    include_internal = "support.internal_notes.read" in tenant_context.permissions
    events, total = ev_repo.list_timeline_for_ticket(
        tenant_context,
        ticket.id,
        include_internal=include_internal,
        limit=limit,
        offset=offset,
    )
    return TimelineListResponse(
        items=[_to_timeline_event(evt) for evt in events],
        total=total,
        limit=limit,
        offset=offset,
    )
