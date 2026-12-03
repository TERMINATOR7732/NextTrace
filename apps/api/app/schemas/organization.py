"""Pydantic schemas for customer organizations."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.domain_errors import DomainValidationError
from app.models.enums import OrganizationStatus
from app.services.validators import normalize_and_validate_slug, validate_display_name


class OrganizationCreateInput(BaseModel):
    """Validated input for creating an organization record."""

    name: str = Field(..., min_length=1, max_length=160)
    slug: str = Field(..., min_length=2, max_length=80)
    status: OrganizationStatus = OrganizationStatus.ACTIVE

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        try:
            return validate_display_name(value, field_label="Organization name")
        except DomainValidationError as exc:
            raise ValueError(str(exc)) from exc

    @field_validator("slug")
    @classmethod
    def _validate_slug(cls, value: str) -> str:
        try:
            return normalize_and_validate_slug(value)
        except DomainValidationError as exc:
            raise ValueError(str(exc)) from exc


class OrganizationRead(BaseModel):
    """Serialized organization boundary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    status: OrganizationStatus
    created_at: datetime
    updated_at: datetime
