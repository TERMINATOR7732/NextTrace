"""Pydantic schemas for internal support engineering ticket workflow endpoints."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import (
    RoleKey,
    TicketActivityType,
    TicketActivityVisibility,
    TicketCategory,
    TicketImpact,
    TicketMessageVisibility,
    TicketPriority,
    TicketStatus,
)


def _clean_non_empty(value: str, *, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be empty.")
    return cleaned


class InternalAssigneeSummary(BaseModel):
    """Minimal internal support engineer summary for assignment selectors."""

    id: uuid.UUID
    display_name: str
    role_keys: list[RoleKey]


class InternalTicketMessageRead(BaseModel):
    """Internal representation of a ticket message with explicit visibility."""

    id: uuid.UUID
    ticket_id: uuid.UUID
    author_user_id: uuid.UUID
    author_display_name: str
    visibility: TicketMessageVisibility
    body: str
    created_at: datetime


class InternalTicketActivityRead(BaseModel):
    """Append-only ticket activity timeline entry."""

    id: uuid.UUID
    ticket_id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    actor_display_name: str | None = None
    event_type: TicketActivityType
    visibility: TicketActivityVisibility
    summary: str
    previous_value: str | None = None
    new_value: str | None = None
    created_at: datetime


class InternalTicketSummary(BaseModel):
    """Internal queue row for authorized support personnel."""

    id: uuid.UUID
    organization_id: uuid.UUID
    organization_name: str
    organization_slug: str
    reference: str
    title: str
    product_service: str
    category: TicketCategory
    impact: TicketImpact
    status: TicketStatus
    priority: TicketPriority
    assigned_engineer_user_id: uuid.UUID | None = None
    assigned_engineer_display_name: str | None = None
    created_at: datetime
    updated_at: datetime


class InternalTicketDetail(InternalTicketSummary):
    """Full internal ticket workspace payload."""

    description: str
    resolved_at: datetime | None = None
    customer_replies_count: int = 0
    internal_notes_count: int = 0
    messages: list[InternalTicketMessageRead] = Field(default_factory=list)
    activity: list[InternalTicketActivityRead] = Field(default_factory=list)


class InternalWorkbenchSummaryResponse(BaseModel):
    """Server-computed queue counts strictly within the user's active support grants."""

    my_queue_count: int
    team_queue_count: int
    unassigned_count: int
    waiting_on_customer_count: int
    recently_updated_24h_count: int


class InternalTicketListResponse(BaseModel):
    """Paginated internal ticket queue response."""

    items: list[InternalTicketSummary]
    total: int
    limit: int
    offset: int


class InternalTicketActivityListResponse(BaseModel):
    """Authorized activity timeline response for a single ticket."""

    items: list[InternalTicketActivityRead]


class InternalTicketAssignmentRequest(BaseModel):
    """Request body for assigning or unassigning an internal engineer."""

    model_config = ConfigDict(extra="forbid")

    assigned_engineer_user_id: uuid.UUID | None


class InternalTicketStatusRequest(BaseModel):
    """Request body for transitioning ticket workflow status."""

    model_config = ConfigDict(extra="forbid")

    status: TicketStatus


class InternalTicketPriorityRequest(BaseModel):
    """Request body for updating ticket triage priority."""

    model_config = ConfigDict(extra="forbid")

    priority: TicketPriority


class InternalTicketMessageCreateRequest(BaseModel):
    """Request body for adding an internal note or customer-visible reply."""

    model_config = ConfigDict(extra="forbid")

    visibility: TicketMessageVisibility
    body: str = Field(..., min_length=1, max_length=10000)

    @field_validator("body")
    @classmethod
    def _validate_body(cls, value: str) -> str:
        return _clean_non_empty(value, field_name="body")
