"""Pydantic schemas for M08 SLA policies, business calendars, and escalations."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    EscalationStatus,
    EscalationTargetType,
    SlaClockStatus,
    SlaEventType,
    SlaMetric,
    TicketCategory,
    TicketPriority,
)


class WorkingIntervalPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: str = Field(..., min_length=4, max_length=5)
    end: str = Field(..., min_length=4, max_length=5)


class BusinessCalendarCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=120)
    timezone: str = Field(..., min_length=2, max_length=64)
    working_days: list[int] = Field(..., min_length=1, max_length=7)
    working_intervals: list[WorkingIntervalPayload] = Field(..., min_length=1, max_length=6)
    holidays: list[str] = Field(default_factory=list)
    exceptional_working_days: dict[str, list[WorkingIntervalPayload]] = Field(default_factory=dict)


class BusinessCalendarUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    timezone: str | None = Field(default=None, min_length=2, max_length=64)
    working_days: list[int] | None = Field(default=None, min_length=1, max_length=7)
    working_intervals: list[WorkingIntervalPayload] | None = Field(
        default=None, min_length=1, max_length=6
    )
    holidays: list[str] | None = None
    exceptional_working_days: dict[str, list[WorkingIntervalPayload]] | None = None
    is_active: bool | None = None


class BusinessCalendarRead(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    timezone: str
    working_days: list[int]
    working_intervals: list[dict[str, str]]
    holidays: list[str]
    exceptional_working_days: dict[str, list[dict[str, str]]]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class EscalationLevelInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level_order: int = Field(..., ge=1, le=20)
    sla_metric: SlaMetric
    trigger_offset_minutes: int = Field(..., ge=-10080, le=10080)
    target_type: EscalationTargetType
    target_role_key: str | None = Field(default=None, max_length=64)
    require_acknowledgement: bool = True
    is_active: bool = True


class EscalationLevelRead(BaseModel):
    id: uuid.UUID
    level_order: int
    sla_metric: SlaMetric
    trigger_offset_minutes: int
    target_type: EscalationTargetType
    target_role_key: str | None = None
    require_acknowledgement: bool
    is_active: bool


class EscalationPolicyCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    levels: list[EscalationLevelInput] = Field(..., min_length=1, max_length=10)


class EscalationPolicyRead(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    description: str | None = None
    is_active: bool
    levels: list[EscalationLevelRead]
    created_at: datetime
    updated_at: datetime


class SlaPolicyCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    priorities: list[TicketPriority] = Field(..., min_length=1)
    categories: list[TicketCategory] | None = None
    first_response_target_minutes: int = Field(..., ge=1, le=525_600)
    resolution_target_minutes: int = Field(..., ge=1, le=525_600)
    use_business_hours: bool = False
    business_calendar_id: uuid.UUID | None = None
    pause_on_waiting_on_customer: bool = True
    escalation_policy_id: uuid.UUID | None = None
    effective_from: datetime | None = None
    effective_until: datetime | None = None


class SlaPolicyUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None
    priorities: list[TicketPriority] | None = Field(default=None, min_length=1)
    categories: list[TicketCategory] | None = None
    first_response_target_minutes: int | None = Field(default=None, ge=1, le=525_600)
    resolution_target_minutes: int | None = Field(default=None, ge=1, le=525_600)
    use_business_hours: bool | None = None
    business_calendar_id: uuid.UUID | None = None
    pause_on_waiting_on_customer: bool | None = None
    escalation_policy_id: uuid.UUID | None = None
    effective_until: datetime | None = None


class SlaPolicyRead(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    description: str | None = None
    version: int
    is_active: bool
    effective_from: datetime
    effective_until: datetime | None = None
    priorities: list[str]
    categories: list[str] | None = None
    first_response_target_minutes: int
    resolution_target_minutes: int
    use_business_hours: bool
    business_calendar_id: uuid.UUID | None = None
    pause_on_waiting_on_customer: bool
    escalation_policy_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class TicketSlaRead(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    ticket_id: uuid.UUID
    sla_policy_id: uuid.UUID | None = None
    policy_name: str
    policy_version: int
    first_response_deadline_at: datetime
    resolution_deadline_at: datetime
    first_response_met_at: datetime | None = None
    resolution_met_at: datetime | None = None
    first_response_breached_at: datetime | None = None
    resolution_breached_at: datetime | None = None
    first_response_status: SlaClockStatus
    resolution_status: SlaClockStatus
    first_response_remaining_seconds: int | None = None
    resolution_remaining_seconds: int | None = None
    is_paused: bool
    paused_at: datetime | None = None
    accumulated_paused_seconds: int
    last_calculated_at: datetime


class TicketSlaEventRead(BaseModel):
    id: uuid.UUID
    ticket_id: uuid.UUID
    event_type: SlaEventType
    summary: str
    actor_user_id: uuid.UUID | None = None
    actor_display_name: str | None = None
    metadata: dict[str, Any]
    created_at: datetime


class TicketEscalationRead(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    ticket_id: uuid.UUID
    ticket_sla_instance_id: uuid.UUID
    level_order: int
    sla_metric: SlaMetric
    target_type: EscalationTargetType
    target_user_id: uuid.UUID | None = None
    target_display_name: str | None = None
    status: EscalationStatus
    triggered_at: datetime
    acknowledged_at: datetime | None = None
    acknowledged_by_user_id: uuid.UUID | None = None
    acknowledged_by_display_name: str | None = None
    resolved_at: datetime | None = None
    resolved_by_user_id: uuid.UUID | None = None
    notes: str | None = None


class EscalationActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: str | None = Field(default=None, max_length=500)


class OrganizationSlaSummaryRead(BaseModel):
    organization_id: uuid.UUID
    total_tracked: int
    active_count: int
    paused_count: int
    response_met_count: int
    response_breached_count: int
    resolution_met_count: int
    resolution_breached_count: int
    open_escalations_count: int


class SlaEvaluateResponse(BaseModel):
    evaluated: int
    breaches_recorded: int
    escalations_triggered: int
