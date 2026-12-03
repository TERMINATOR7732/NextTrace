"""Pydantic schemas for customer-facing support ticket endpoints."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import TicketCategory, TicketImpact, TicketStatus


def _clean_required_text(value: str, *, field_name: str, min_length: int) -> str:
    cleaned = value.strip()
    if len(cleaned) < min_length:
        raise ValueError(f"{field_name} must be at least {min_length} non-whitespace characters.")
    return cleaned


class TicketCreateRequest(BaseModel):
    """Customer ticket creation payload; server enforces tenant, creator, and initial status."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=10, max_length=10000)
    product_service: str = Field(..., min_length=2, max_length=120)
    category: TicketCategory
    impact: TicketImpact

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str) -> str:
        return _clean_required_text(value, field_name="title", min_length=3)

    @field_validator("description")
    @classmethod
    def _validate_description(cls, value: str) -> str:
        return _clean_required_text(value, field_name="description", min_length=10)

    @field_validator("product_service")
    @classmethod
    def _validate_product_service(cls, value: str) -> str:
        return _clean_required_text(value, field_name="product_service", min_length=2)


class CustomerTicketSummary(BaseModel):
    """Customer-safe ticket summary for portal list views."""

    id: uuid.UUID
    organization_id: uuid.UUID
    reference: str
    title: str
    product_service: str
    category: TicketCategory
    impact: TicketImpact
    status: TicketStatus
    created_at: datetime
    updated_at: datetime


class CustomerTicketReplyRead(BaseModel):
    """Customer-visible reply on a support ticket (excludes internal notes and user IDs)."""

    id: uuid.UUID
    author_display_name: str
    body: str
    created_at: datetime


class CustomerTicketDetail(CustomerTicketSummary):
    """Customer-safe ticket detail view (excludes internal notes and staff identifiers)."""

    description: str
    assigned_engineer_display_name: str | None = None
    resolved_at: datetime | None = None
    customer_replies: list[CustomerTicketReplyRead] = Field(default_factory=list)


class CustomerTicketListResponse(BaseModel):
    """Paginated list of customer-visible tickets for a single organization."""

    items: list[CustomerTicketSummary]
    total: int
    limit: int
    offset: int
