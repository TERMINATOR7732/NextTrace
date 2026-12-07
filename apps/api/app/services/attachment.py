"""Service layer for secure customer ticket and internal investigation evidence attachments."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import BinaryIO

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.domain_errors import NotFoundError
from app.models.attachment import FileAttachment
from app.models.enums import (
    AttachmentAuditEventType,
    AttachmentAvailabilityStatus,
    AttachmentScanStatus,
    AttachmentVisibility,
)
from app.models.ticket import InvestigationEvidence, Ticket
from app.models.user import User
from app.repositories.attachment import (
    count_active_evidence_attachments,
    count_active_ticket_attachments,
    get_customer_ticket_attachment,
    get_internal_ticket_attachment,
    list_customer_ticket_attachments,
    list_internal_evidence_attachments,
    record_attachment_audit_event,
)
from app.repositories.evidence import EvidenceRepository
from app.repositories.ticket import TicketRepository
from app.schemas.attachment import (
    AttachmentDeleteResponse,
    CustomerAttachmentRead,
    InternalAttachmentRead,
)
from app.security.uploads import (
    UploadValidationError,
    generate_opaque_object_key,
    validate_upload_metadata,
    verify_file_signature,
)
from app.storage.base import StorageError, StorageLimitExceededError, StorageProvider
from app.tenancy.models import TenantContext

_UPLOAD_CHUNK_SIZE = 65536
_SIGNATURE_SAMPLE_BYTES = 8192


def _iter_upload_and_validate(
    *,
    file_obj: BinaryIO,
    extension: str,
    max_bytes: int,
) -> Iterator[bytes]:
    """Stream upload chunks while enforcing size and validating magic-byte signature early."""
    sample_buf = bytearray()
    total_bytes = 0
    json_buf = bytearray() if extension == ".json" else None
    signature_checked = False

    while True:
        chunk = file_obj.read(_UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > max_bytes:
            raise StorageLimitExceededError(
                f"Upload exceeds maximum allowed size of {max_bytes} bytes"
            )

        if len(sample_buf) < _SIGNATURE_SAMPLE_BYTES:
            needed = _SIGNATURE_SAMPLE_BYTES - len(sample_buf)
            sample_buf.extend(chunk[:needed])

        if json_buf is not None:
            json_buf.extend(chunk)

        if not signature_checked and len(sample_buf) >= 16:
            verify_file_signature(
                extension=extension,
                sample_bytes=bytes(sample_buf),
                full_bytes_for_json=None,
            )
            signature_checked = True

        yield chunk

    if total_bytes == 0:
        raise UploadValidationError("Uploaded file is empty")

    # Always run final signature check (handles small files < 16 bytes and full JSON parsing).
    verify_file_signature(
        extension=extension,
        sample_bytes=bytes(sample_buf),
        full_bytes_for_json=bytes(json_buf) if json_buf is not None else None,
    )


def _to_internal_read(db: Session, attachment: FileAttachment) -> InternalAttachmentRead:
    uploader = db.scalar(select(User).where(User.id == attachment.uploaded_by_user_id))
    return InternalAttachmentRead(
        id=attachment.id,
        organization_id=attachment.organization_id,
        ticket_id=attachment.ticket_id,
        evidence_id=attachment.evidence_id,
        visibility=AttachmentVisibility(attachment.visibility),
        display_filename=attachment.display_filename,
        content_type=attachment.content_type,
        size_bytes=attachment.size_bytes,
        sha256_checksum=attachment.sha256_checksum,
        uploaded_by_user_id=attachment.uploaded_by_user_id,
        uploaded_by_display_name=uploader.display_name if uploader is not None else None,
        storage_provider=attachment.storage_provider,
        scan_status=AttachmentScanStatus(attachment.scan_status),
        availability_status=AttachmentAvailabilityStatus(attachment.availability_status),
        deleted_at=attachment.deleted_at,
        created_at=attachment.created_at,
    )


def _perform_upload(
    db: Session,
    *,
    organization_id: uuid.UUID,
    ticket: Ticket,
    evidence: InvestigationEvidence | None,
    visibility: AttachmentVisibility,
    actor_user_id: uuid.UUID,
    raw_filename: str | None,
    declared_content_type: str | None,
    file_obj: BinaryIO,
    settings: Settings,
    storage: StorageProvider,
) -> FileAttachment:
    try:
        header = validate_upload_metadata(
            raw_filename=raw_filename,
            declared_content_type=declared_content_type,
        )
    except UploadValidationError as exc:
        record_attachment_audit_event(
            db,
            organization_id=organization_id,
            attachment_id=None,
            ticket_id=ticket.id,
            evidence_id=evidence.id if evidence else None,
            actor_user_id=actor_user_id,
            event_type=AttachmentAuditEventType.REJECTED.value,
            details_json={"reason": str(exc)},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    attachment_id = uuid.uuid4()
    object_key = generate_opaque_object_key(
        organization_id=organization_id,
        attachment_id=attachment_id,
    )

    try:
        stored = storage.store_stream(
            object_key=object_key,
            chunks=_iter_upload_and_validate(
                file_obj=file_obj,
                extension=header.extension,
                max_bytes=settings.attachment_max_size_bytes,
            ),
            max_bytes=settings.attachment_max_size_bytes,
            content_type=header.canonical_content_type,
        )
    except UploadValidationError as exc:
        record_attachment_audit_event(
            db,
            organization_id=organization_id,
            attachment_id=None,
            ticket_id=ticket.id,
            evidence_id=evidence.id if evidence else None,
            actor_user_id=actor_user_id,
            event_type=AttachmentAuditEventType.REJECTED.value,
            details_json={"reason": str(exc), "extension": header.extension},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except StorageLimitExceededError as exc:
        record_attachment_audit_event(
            db,
            organization_id=organization_id,
            attachment_id=None,
            ticket_id=ticket.id,
            evidence_id=evidence.id if evidence else None,
            actor_user_id=actor_user_id,
            event_type=AttachmentAuditEventType.REJECTED.value,
            details_json={
                "reason": "file_too_large",
                "max_bytes": settings.attachment_max_size_bytes,
            },
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Attachment storage is currently unavailable",
        ) from exc

    if settings.attachment_require_av_scan:
        # Fail-closed when AV scanning is required and no live scanner is configured.
        scan_status = AttachmentScanStatus.QUARANTINED.value
        availability_status = AttachmentAvailabilityStatus.QUARANTINED.value
    else:
        scan_status = AttachmentScanStatus.NOT_SCANNED.value
        availability_status = AttachmentAvailabilityStatus.AVAILABLE.value

    attachment = FileAttachment(
        id=attachment_id,
        organization_id=organization_id,
        ticket_id=ticket.id,
        evidence_id=evidence.id if evidence else None,
        visibility=visibility.value,
        display_filename=header.display_filename,
        object_key=stored.object_key,
        content_type=header.canonical_content_type,
        size_bytes=stored.size_bytes,
        sha256_checksum=stored.sha256_checksum,
        uploaded_by_user_id=actor_user_id,
        storage_provider=stored.provider_name,
        scan_status=scan_status,
        availability_status=availability_status,
    )

    try:
        with db.begin_nested():
            db.add(attachment)
            db.flush()
            record_attachment_audit_event(
                db,
                organization_id=organization_id,
                attachment_id=attachment.id,
                ticket_id=ticket.id,
                evidence_id=evidence.id if evidence else None,
                actor_user_id=actor_user_id,
                event_type=AttachmentAuditEventType.UPLOADED.value,
                details_json={
                    "visibility": visibility.value,
                    "content_type": header.canonical_content_type,
                    "size_bytes": stored.size_bytes,
                    "sha256": stored.sha256_checksum,
                    "scan_status": scan_status,
                },
            )
            if scan_status == AttachmentScanStatus.QUARANTINED.value:
                record_attachment_audit_event(
                    db,
                    organization_id=organization_id,
                    attachment_id=attachment.id,
                    ticket_id=ticket.id,
                    evidence_id=evidence.id if evidence else None,
                    actor_user_id=actor_user_id,
                    event_type=AttachmentAuditEventType.QUARANTINED.value,
                    details_json={"reason": "av_scanner_unavailable_fail_closed"},
                )
    except SQLAlchemyError:
        # Compensate so DB failure never leaves an orphaned permanent object.
        try:
            storage.delete_object(stored.object_key)
        except StorageError:
            pass
        raise

    return attachment


def upload_customer_ticket_attachment(
    db: Session,
    *,
    tenant_context: TenantContext,
    ticket_id: uuid.UUID,
    raw_filename: str | None,
    declared_content_type: str | None,
    file_obj: BinaryIO,
    settings: Settings,
    storage: StorageProvider,
) -> CustomerAttachmentRead:
    """Upload a customer-visible attachment to a ticket in the verified organization."""
    ticket = TicketRepository(db).get_by_id_for_tenant(tenant_context, ticket_id)
    if ticket is None:
        raise NotFoundError("Ticket not found")

    active_count = count_active_ticket_attachments(
        db,
        organization_id=tenant_context.organization_id,
        ticket_id=ticket.id,
    )
    if active_count >= settings.attachment_max_count_per_ticket:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Maximum of {settings.attachment_max_count_per_ticket} "
                "attachments per ticket reached"
            ),
        )

    attachment = _perform_upload(
        db,
        organization_id=tenant_context.organization_id,
        ticket=ticket,
        evidence=None,
        visibility=AttachmentVisibility.CUSTOMER_VISIBLE,
        actor_user_id=tenant_context.actor_user_id,
        raw_filename=raw_filename,
        declared_content_type=declared_content_type,
        file_obj=file_obj,
        settings=settings,
        storage=storage,
    )
    return CustomerAttachmentRead.model_validate(attachment)


def list_customer_attachments_for_ticket(
    db: Session,
    *,
    tenant_context: TenantContext,
    ticket_id: uuid.UUID,
) -> list[CustomerAttachmentRead]:
    """List customer-visible available attachments for an authorized ticket."""
    ticket = TicketRepository(db).get_by_id_for_tenant(tenant_context, ticket_id)
    if ticket is None:
        raise NotFoundError("Ticket not found")

    rows = list_customer_ticket_attachments(
        db,
        organization_id=tenant_context.organization_id,
        ticket_id=ticket.id,
    )
    return [CustomerAttachmentRead.model_validate(r) for r in rows]


def prepare_customer_attachment_download(
    db: Session,
    *,
    tenant_context: TenantContext,
    ticket_id: uuid.UUID,
    attachment_id: uuid.UUID,
) -> FileAttachment:
    """Authorize and audit a customer download before retrieving object bytes."""
    attachment = get_customer_ticket_attachment(
        db,
        organization_id=tenant_context.organization_id,
        ticket_id=ticket_id,
        attachment_id=attachment_id,
    )
    if attachment is None:
        raise NotFoundError("Attachment not found")

    record_attachment_audit_event(
        db,
        organization_id=tenant_context.organization_id,
        attachment_id=attachment.id,
        ticket_id=attachment.ticket_id,
        evidence_id=None,
        actor_user_id=tenant_context.actor_user_id,
        event_type=AttachmentAuditEventType.DOWNLOADED.value,
        details_json={"surface": "customer_portal"},
    )
    return attachment


def upload_internal_evidence_attachment(
    db: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
    evidence_id: uuid.UUID,
    raw_filename: str | None,
    declared_content_type: str | None,
    file_obj: BinaryIO,
    settings: Settings,
    storage: StorageProvider,
) -> InternalAttachmentRead:
    """Upload an internal-only attachment strictly bound to an evidence record on the ticket."""
    evidence = EvidenceRepository(db).get_by_id_for_ticket(
        tenant_context,
        ticket_id=ticket.id,
        evidence_id=evidence_id,
    )
    if evidence is None:
        raise NotFoundError("Investigation evidence not found")

    active_count = count_active_evidence_attachments(
        db,
        organization_id=tenant_context.organization_id,
        ticket_id=ticket.id,
        evidence_id=evidence.id,
    )
    if active_count >= settings.attachment_max_count_per_evidence:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Maximum of {settings.attachment_max_count_per_evidence} "
                "attachments per evidence record reached"
            ),
        )

    attachment = _perform_upload(
        db,
        organization_id=tenant_context.organization_id,
        ticket=ticket,
        evidence=evidence,
        visibility=AttachmentVisibility.INTERNAL_ONLY,
        actor_user_id=tenant_context.actor_user_id,
        raw_filename=raw_filename,
        declared_content_type=declared_content_type,
        file_obj=file_obj,
        settings=settings,
        storage=storage,
    )
    return _to_internal_read(db, attachment)


def list_internal_attachments_for_evidence(
    db: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
    evidence_id: uuid.UUID,
) -> list[InternalAttachmentRead]:
    """List non-deleted internal attachments for an authorized evidence record."""
    evidence = EvidenceRepository(db).get_by_id_for_ticket(
        tenant_context,
        ticket_id=ticket.id,
        evidence_id=evidence_id,
    )
    if evidence is None:
        raise NotFoundError("Investigation evidence not found")

    rows = list_internal_evidence_attachments(
        db,
        organization_id=tenant_context.organization_id,
        ticket_id=ticket.id,
        evidence_id=evidence.id,
    )
    return [_to_internal_read(db, r) for r in rows]


def list_internal_ticket_customer_attachments(
    db: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
) -> list[InternalAttachmentRead]:
    """List customer-visible attachments on an authorized ticket for internal PSE inspection."""
    rows = list_customer_ticket_attachments(
        db,
        organization_id=tenant_context.organization_id,
        ticket_id=ticket.id,
    )
    return [_to_internal_read(db, r) for r in rows]


def get_internal_attachment_detail(
    db: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
    attachment_id: uuid.UUID,
) -> InternalAttachmentRead:
    """Retrieve internal attachment metadata within the authorized ticket scope."""
    attachment = get_internal_ticket_attachment(
        db,
        organization_id=tenant_context.organization_id,
        ticket_id=ticket.id,
        attachment_id=attachment_id,
    )
    if attachment is None:
        raise NotFoundError("Attachment not found")
    return _to_internal_read(db, attachment)


def prepare_internal_attachment_download(
    db: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
    attachment_id: uuid.UUID,
) -> FileAttachment:
    """Authorize and audit an internal download before streaming object bytes."""
    attachment = get_internal_ticket_attachment(
        db,
        organization_id=tenant_context.organization_id,
        ticket_id=ticket.id,
        attachment_id=attachment_id,
    )
    if (
        attachment is None
        or attachment.availability_status != AttachmentAvailabilityStatus.AVAILABLE.value
    ):
        raise NotFoundError("Attachment not found")

    record_attachment_audit_event(
        db,
        organization_id=tenant_context.organization_id,
        attachment_id=attachment.id,
        ticket_id=attachment.ticket_id,
        evidence_id=attachment.evidence_id,
        actor_user_id=tenant_context.actor_user_id,
        event_type=AttachmentAuditEventType.DOWNLOADED.value,
        details_json={"surface": "internal_workbench"},
    )
    return attachment


def delete_internal_attachment(
    db: Session,
    *,
    tenant_context: TenantContext,
    ticket: Ticket,
    attachment_id: uuid.UUID,
    storage: StorageProvider,
) -> AttachmentDeleteResponse:
    """Soft-delete an internal attachment and remove its backing object idempotently."""
    attachment = get_internal_ticket_attachment(
        db,
        organization_id=tenant_context.organization_id,
        ticket_id=ticket.id,
        attachment_id=attachment_id,
    )
    if attachment is None:
        raise NotFoundError("Attachment not found")

    if attachment.availability_status != AttachmentAvailabilityStatus.DELETED.value:
        now = datetime.now(UTC)
        attachment.availability_status = AttachmentAvailabilityStatus.DELETED.value
        attachment.deleted_at = now
        attachment.deleted_by_user_id = tenant_context.actor_user_id
        db.flush()
        record_attachment_audit_event(
            db,
            organization_id=tenant_context.organization_id,
            attachment_id=attachment.id,
            ticket_id=attachment.ticket_id,
            evidence_id=attachment.evidence_id,
            actor_user_id=tenant_context.actor_user_id,
            event_type=AttachmentAuditEventType.DELETED.value,
            details_json={"visibility": attachment.visibility},
        )
        try:
            storage.delete_object(attachment.object_key)
        except StorageError:
            pass

    return AttachmentDeleteResponse(
        id=attachment.id,
        availability_status=AttachmentAvailabilityStatus(attachment.availability_status),
        deleted_at=attachment.deleted_at or datetime.now(UTC),
    )
