"""Pydantic schemas for M12 Notification & Communication Engine."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import NotificationAudience, NotificationCategory, NotificationChannel


class NotificationRead(BaseModel):
    """Serialized in-app notification returned to its authorized recipient."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID | None
    audience: NotificationAudience
    event_type: str
    category: NotificationCategory
    channel: NotificationChannel
    title: str
    safe_summary: str
    resource_type: str
    resource_id: uuid.UUID | None
    resource_path: str | None = None
    is_mandatory: bool
    read_at: datetime | None
    created_at: datetime


class NotificationListResponse(BaseModel):
    """Paginated notification inbox payload."""

    items: list[NotificationRead]
    total: int
    unread_count: int
    limit: int
    offset: int


class NotificationUnreadCountResponse(BaseModel):
    """Unread notification counter response."""

    unread_count: int


class NotificationMarkAllReadResponse(BaseModel):
    """Bulk mark-all-read response."""

    updated_count: int


class NotificationPreferenceItem(BaseModel):
    """Single category preference state for the authenticated user."""

    category: NotificationCategory
    label: str
    description: str
    in_app_enabled: bool
    email_enabled: bool
    non_essential_enabled: bool
    is_mandatory: bool
    email_provider_configured: bool


class NotificationPreferenceListResponse(BaseModel):
    """User's effective notification preferences across allowed categories."""

    items: list[NotificationPreferenceItem]


class NotificationPreferenceUpdateItem(BaseModel):
    """Validated preference update for one category."""

    model_config = ConfigDict(extra="forbid")

    category: NotificationCategory
    in_app_enabled: bool
    email_enabled: bool
    non_essential_enabled: bool = True


class NotificationPreferenceUpdateRequest(BaseModel):
    """Batch preference update request."""

    model_config = ConfigDict(extra="forbid")

    preferences: list[NotificationPreferenceUpdateItem] = Field(min_length=1, max_length=10)


class NotificationDeliveryHealthResponse(BaseModel):
    """Internal administrative summary of outbox queue health and provider configuration."""

    pending_count: int
    processing_count: int
    delivered_count: int
    failed_count: int
    cancelled_count: int
    permanently_failed_count: int
    expired_lease_count: int
    email_enabled: bool
    email_provider: str
    recent_error_codes: list[str]
