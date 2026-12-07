"""Pydantic schemas for customer ticket and internal investigation evidence attachments."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import (
    AttachmentAvailabilityStatus,
    AttachmentScanStatus,
    AttachmentVisibility,
)


class CustomerAttachmentRead(BaseModel):
    """Customer-safe attachment metadata (never exposes storage keys or internal paths)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_id: uuid.UUID
    display_filename: str
    content_type: str
    size_bytes: int
    sha256_checksum: str
    scan_status: AttachmentScanStatus
    created_at: datetime


class InternalAttachmentRead(BaseModel):
    """Internal PSE attachment metadata (excludes raw filesystem/S3 paths)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    ticket_id: uuid.UUID
    evidence_id: uuid.UUID | None
    visibility: AttachmentVisibility
    display_filename: str
    content_type: str
    size_bytes: int
    sha256_checksum: str
    uploaded_by_user_id: uuid.UUID
    uploaded_by_display_name: str | None = None
    storage_provider: str
    scan_status: AttachmentScanStatus
    availability_status: AttachmentAvailabilityStatus
    deleted_at: datetime | None = None
    created_at: datetime


class AttachmentDeleteResponse(BaseModel):
    """Confirmation payload returned when an internal attachment is disabled/deleted."""

    id: uuid.UUID
    availability_status: AttachmentAvailabilityStatus
    deleted_at: datetime
