"""SQLAlchemy ORM models for secure file attachments and attachment audit events."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.enums import (
    AttachmentAvailabilityStatus,
    AttachmentScanStatus,
    AttachmentVisibility,
)
from app.models.mixins import TimestampMixin


class FileAttachment(TimestampMixin, Base):
    """Tenant-scoped metadata for customer ticket and internal investigation evidence files."""

    __tablename__ = "file_attachments"
    __table_args__ = (
        CheckConstraint(
            "visibility IN ('customer_visible', 'internal_only')",
            name="visibility_valid",
        ),
        CheckConstraint(
            "scan_status IN ('not_scanned', 'pending_scan', 'clean', 'quarantined', 'rejected')",
            name="scan_status_valid",
        ),
        CheckConstraint(
            "availability_status IN ('available', 'deleted', 'quarantined')",
            name="availability_status_valid",
        ),
        CheckConstraint(
            "storage_provider IN ('local', 's3')",
            name="storage_provider_valid",
        ),
        CheckConstraint("size_bytes > 0", name="size_bytes_positive"),
        CheckConstraint(
            "(visibility = 'customer_visible' AND evidence_id IS NULL) "
            "OR (visibility = 'internal_only' AND evidence_id IS NOT NULL)",
            name="parent_context_consistent",
        ),
        Index("ix_file_attachments_org_ticket", "organization_id", "ticket_id", "created_at"),
        Index(
            "ix_file_attachments_org_evidence",
            "organization_id",
            "evidence_id",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
    )
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("investigation_evidence.id", ondelete="CASCADE"),
        nullable=True,
    )
    visibility: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=AttachmentVisibility.CUSTOMER_VISIBLE.value,
    )
    display_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    object_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    storage_provider: Mapped[str] = mapped_column(String(24), nullable=False)
    scan_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default=AttachmentScanStatus.NOT_SCANNED.value,
    )
    availability_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default=AttachmentAvailabilityStatus.AVAILABLE.value,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class AttachmentAuditEvent(Base):
    """Append-only audit log for attachment upload, rejection, download, scan, and deletion."""

    __tablename__ = "attachment_audit_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('uploaded', 'rejected', 'downloaded', "
            "'deleted', 'quarantined', 'scan_updated')",
            name="event_type_valid",
        ),
        Index(
            "ix_attachment_audit_events_org_ticket_created",
            "organization_id",
            "ticket_id",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("file_attachments.id", ondelete="SET NULL"),
        nullable=True,
    )
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=True,
    )
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("investigation_evidence.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    details_json: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
