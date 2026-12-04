"""Pydantic schemas for internal investigation evidence and unified timeline endpoints."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import (
    EvidenceCategory,
    EvidenceClassification,
    EvidenceVisibility,
    TicketActivityType,
    TicketActivityVisibility,
)

MAX_EVIDENCE_CONTENT_LENGTH = 16384
MAX_METADATA_KEYS = 20

MetadataValue = str | int | float | bool


def _clean_text(value: str, *, field_name: str, min_length: int) -> str:
    if "\x00" in value:
        raise ValueError(f"{field_name} contains invalid control characters.")
    cleaned = value.strip()
    if len(cleaned) < min_length:
        raise ValueError(f"{field_name} must be at least {min_length} non-whitespace characters.")
    return cleaned


def _validate_metadata_dict(
    value: dict[str, MetadataValue] | None,
) -> dict[str, MetadataValue] | None:
    if value is None:
        return None
    if len(value) > MAX_METADATA_KEYS:
        raise ValueError(f"metadata cannot contain more than {MAX_METADATA_KEYS} entries.")
    cleaned: dict[str, MetadataValue] = {}
    for key, val in value.items():
        clean_key = key.strip()
        if not clean_key or len(clean_key) > 64:
            raise ValueError("metadata keys must be 1..64 characters.")
        if isinstance(val, str):
            if "\x00" in val or len(val) > 256:
                raise ValueError("metadata string values must be <= 256 characters.")
            cleaned[clean_key] = val.strip()
        else:
            cleaned[clean_key] = val
    return cleaned


class EvidenceCreateRequest(BaseModel):
    """Create payload for internal investigation evidence."""

    model_config = ConfigDict(extra="forbid")

    category: EvidenceCategory
    classification: EvidenceClassification = EvidenceClassification.INCONCLUSIVE
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=3, max_length=2000)
    content: str = Field(..., min_length=1, max_length=MAX_EVIDENCE_CONTENT_LENGTH)
    source_reference: str | None = Field(default=None, max_length=256)
    metadata: dict[str, MetadataValue] | None = None

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str) -> str:
        return _clean_text(value, field_name="title", min_length=3)

    @field_validator("description")
    @classmethod
    def _validate_description(cls, value: str) -> str:
        return _clean_text(value, field_name="description", min_length=3)

    @field_validator("content")
    @classmethod
    def _validate_content(cls, value: str) -> str:
        return _clean_text(value, field_name="content", min_length=1)

    @field_validator("source_reference")
    @classmethod
    def _validate_source_ref(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if "\x00" in cleaned:
            raise ValueError("source_reference contains invalid control characters.")
        return cleaned

    @field_validator("metadata")
    @classmethod
    def _validate_metadata(
        cls, value: dict[str, MetadataValue] | None
    ) -> dict[str, MetadataValue] | None:
        return _validate_metadata_dict(value)


class EvidenceUpdateRequest(BaseModel):
    """Partial update payload for investigation evidence (ownership fields forbidden)."""

    model_config = ConfigDict(extra="forbid")

    category: EvidenceCategory | None = None
    classification: EvidenceClassification | None = None
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=3, max_length=2000)
    content: str | None = Field(default=None, min_length=1, max_length=MAX_EVIDENCE_CONTENT_LENGTH)
    source_reference: str | None = Field(default=None, max_length=256)
    metadata: dict[str, MetadataValue] | None = None

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str | None) -> str | None:
        return _clean_text(value, field_name="title", min_length=3) if value is not None else None

    @field_validator("description")
    @classmethod
    def _validate_description(cls, value: str | None) -> str | None:
        return (
            _clean_text(value, field_name="description", min_length=3)
            if value is not None
            else None
        )

    @field_validator("content")
    @classmethod
    def _validate_content(cls, value: str | None) -> str | None:
        return (
            _clean_text(value, field_name="content", min_length=1)
            if value is not None
            else None
        )

    @field_validator("source_reference")
    @classmethod
    def _validate_source_ref(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if "\x00" in cleaned:
            raise ValueError("source_reference contains invalid control characters.")
        return cleaned

    @field_validator("metadata")
    @classmethod
    def _validate_metadata(
        cls, value: dict[str, MetadataValue] | None
    ) -> dict[str, MetadataValue] | None:
        return _validate_metadata_dict(value)

    @model_validator(mode="after")
    def _require_at_least_one_field(self) -> "EvidenceUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided for evidence update.")
        return self


class EvidenceRead(BaseModel):
    """Internal-only investigation evidence DTO."""

    id: uuid.UUID
    organization_id: uuid.UUID
    ticket_id: uuid.UUID
    category: EvidenceCategory
    classification: EvidenceClassification
    visibility: EvidenceVisibility
    title: str
    description: str
    content: str
    source_reference: str | None = None
    metadata: dict[str, MetadataValue] | None = None
    created_by_user_id: uuid.UUID
    created_by_display_name: str
    updated_by_user_id: uuid.UUID | None = None
    updated_by_display_name: str | None = None
    created_at: datetime
    updated_at: datetime


class EvidenceListResponse(BaseModel):
    """Paginated internal investigation evidence list."""

    items: list[EvidenceRead]
    total: int
    limit: int
    offset: int


class TimelineEventRead(BaseModel):
    """Chronological investigation & audit timeline event DTO."""

    id: uuid.UUID
    ticket_id: uuid.UUID
    event_type: TicketActivityType
    visibility: TicketActivityVisibility
    actor_user_id: uuid.UUID | None = None
    actor_display_name: str | None = None
    is_system_event: bool
    summary: str
    previous_value: str | None = None
    new_value: str | None = None
    created_at: datetime


class TimelineListResponse(BaseModel):
    """Paginated chronological investigation timeline response."""

    items: list[TimelineEventRead]
    total: int
    limit: int
    offset: int
