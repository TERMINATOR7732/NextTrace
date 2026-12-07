"""Tenant-scoped repository for file attachments and attachment audit events."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.attachment import AttachmentAuditEvent, FileAttachment
from app.models.enums import AttachmentAvailabilityStatus, AttachmentVisibility


def count_active_ticket_attachments(
    db: Session,
    *,
    organization_id: uuid.UUID,
    ticket_id: uuid.UUID,
    visibility: AttachmentVisibility | None = None,
) -> int:
    """Count non-deleted attachments attached directly to a ticket."""
    stmt = (
        select(func.count(FileAttachment.id))
        .where(
            FileAttachment.organization_id == organization_id,
            FileAttachment.ticket_id == ticket_id,
            FileAttachment.evidence_id.is_(None),
            FileAttachment.availability_status != AttachmentAvailabilityStatus.DELETED.value,
        )
    )
    if visibility is not None:
        stmt = stmt.where(FileAttachment.visibility == visibility.value)
    return int(db.scalar(stmt) or 0)


def count_active_evidence_attachments(
    db: Session,
    *,
    organization_id: uuid.UUID,
    ticket_id: uuid.UUID,
    evidence_id: uuid.UUID,
) -> int:
    """Count non-deleted attachments for a specific investigation evidence record."""
    stmt = select(func.count(FileAttachment.id)).where(
        FileAttachment.organization_id == organization_id,
        FileAttachment.ticket_id == ticket_id,
        FileAttachment.evidence_id == evidence_id,
        FileAttachment.availability_status != AttachmentAvailabilityStatus.DELETED.value,
    )
    return int(db.scalar(stmt) or 0)


def list_customer_ticket_attachments(
    db: Session,
    *,
    organization_id: uuid.UUID,
    ticket_id: uuid.UUID,
) -> list[FileAttachment]:
    """List only customer-visible, available attachments for a ticket."""
    stmt = (
        select(FileAttachment)
        .where(
            FileAttachment.organization_id == organization_id,
            FileAttachment.ticket_id == ticket_id,
            FileAttachment.evidence_id.is_(None),
            FileAttachment.visibility == AttachmentVisibility.CUSTOMER_VISIBLE.value,
            FileAttachment.availability_status == AttachmentAvailabilityStatus.AVAILABLE.value,
        )
        .order_by(FileAttachment.created_at.asc(), FileAttachment.id.asc())
    )
    return list(db.scalars(stmt).all())


def get_customer_ticket_attachment(
    db: Session,
    *,
    organization_id: uuid.UUID,
    ticket_id: uuid.UUID,
    attachment_id: uuid.UUID,
) -> FileAttachment | None:
    """Fetch a single customer-visible, available attachment scoped strictly to org+ticket."""
    stmt = select(FileAttachment).where(
        FileAttachment.id == attachment_id,
        FileAttachment.organization_id == organization_id,
        FileAttachment.ticket_id == ticket_id,
        FileAttachment.evidence_id.is_(None),
        FileAttachment.visibility == AttachmentVisibility.CUSTOMER_VISIBLE.value,
        FileAttachment.availability_status == AttachmentAvailabilityStatus.AVAILABLE.value,
    )
    return db.scalar(stmt)


def list_internal_evidence_attachments(
    db: Session,
    *,
    organization_id: uuid.UUID,
    ticket_id: uuid.UUID,
    evidence_id: uuid.UUID,
) -> list[FileAttachment]:
    """List non-deleted attachments for an investigation evidence record."""
    stmt = (
        select(FileAttachment)
        .where(
            FileAttachment.organization_id == organization_id,
            FileAttachment.ticket_id == ticket_id,
            FileAttachment.evidence_id == evidence_id,
            FileAttachment.visibility == AttachmentVisibility.INTERNAL_ONLY.value,
            FileAttachment.availability_status != AttachmentAvailabilityStatus.DELETED.value,
        )
        .order_by(FileAttachment.created_at.asc(), FileAttachment.id.asc())
    )
    return list(db.scalars(stmt).all())


def get_internal_ticket_attachment(
    db: Session,
    *,
    organization_id: uuid.UUID,
    ticket_id: uuid.UUID,
    attachment_id: uuid.UUID,
) -> FileAttachment | None:
    """Fetch any attachment belonging to the authorized organization and ticket."""
    stmt = select(FileAttachment).where(
        FileAttachment.id == attachment_id,
        FileAttachment.organization_id == organization_id,
        FileAttachment.ticket_id == ticket_id,
    )
    return db.scalar(stmt)


def record_attachment_audit_event(
    db: Session,
    *,
    organization_id: uuid.UUID,
    attachment_id: uuid.UUID | None,
    ticket_id: uuid.UUID | None,
    evidence_id: uuid.UUID | None,
    actor_user_id: uuid.UUID | None,
    event_type: str,
    details_json: dict[str, object] | None = None,
) -> AttachmentAuditEvent:
    """Append a structured attachment audit event (never storing file bytes)."""
    event = AttachmentAuditEvent(
        organization_id=organization_id,
        attachment_id=attachment_id,
        ticket_id=ticket_id,
        evidence_id=evidence_id,
        actor_user_id=actor_user_id,
        event_type=event_type,
        details_json=details_json,
    )
    db.add(event)
    db.flush()
    return event
