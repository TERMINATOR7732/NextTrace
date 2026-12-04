"""Pydantic schemas for M09 Incident, Problem, and Post-Incident Review APIs."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    CorrectiveActionStatus,
    IncidentSeverity,
    IncidentStatus,
    ProblemStatus,
    TicketPriority,
)


class IncidentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=10000)
    severity: IncidentSeverity = IncidentSeverity.SEV3
    category: str = Field(default="availability", min_length=2, max_length=64)
    affected_services: list[str] = Field(default_factory=list, max_length=25)
    impact_description: str | None = Field(default=None, max_length=5000)
    is_shared: bool = False
    started_at: datetime | None = None
    organization_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)
    owner_user_id: uuid.UUID | None = None
    commander_user_id: uuid.UUID | None = None


class IncidentUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=3, max_length=10000)
    category: str | None = Field(default=None, min_length=2, max_length=64)
    affected_services: list[str] | None = Field(default=None, max_length=25)
    impact_description: str | None = Field(default=None, max_length=5000)
    mitigation_summary: str | None = Field(default=None, max_length=5000)
    is_shared: bool | None = None
    started_at: datetime | None = None


class IncidentTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: IncidentStatus
    justification: str | None = Field(default=None, min_length=3, max_length=2000)
    mitigation_summary: str | None = Field(default=None, max_length=5000)


class IncidentSeverityChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    severity: IncidentSeverity
    reason: str = Field(min_length=3, max_length=1000)


class IncidentAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    owner_user_id: uuid.UUID | None = None
    commander_user_id: uuid.UUID | None = None


class IncidentOrganizationAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: uuid.UUID


class IncidentTicketLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: uuid.UUID


class IncidentTicketUnlinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=255)


class IncidentEvidenceLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: uuid.UUID


class IncidentNoteCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=2, max_length=255)
    body: str = Field(min_length=1, max_length=10000)


class IncidentCustomerUpdatePublishRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    title: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=3, max_length=10000)
    confirm_customer_visible: bool = False


class IncidentOrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    organization_name: str
    organization_slug: str
    added_by_user_id: uuid.UUID
    created_at: datetime


class IncidentLinkedTicketResponse(BaseModel):
    link_id: uuid.UUID
    ticket_id: uuid.UUID
    organization_id: uuid.UUID
    organization_name: str
    reference: str
    title: str
    status: str
    priority: str
    impact: str
    sla_status: str | None = None
    first_response_due_at: datetime | None = None
    resolution_due_at: datetime | None = None
    escalation_count: int = 0
    linked_at: datetime
    unlinked_at: datetime | None = None
    unlink_reason: str | None = None


class IncidentEvidenceLinkResponse(BaseModel):
    id: uuid.UUID
    evidence_id: uuid.UUID
    organization_id: uuid.UUID
    ticket_id: uuid.UUID
    title: str
    category: str
    visibility: str
    linked_at: datetime


class IncidentTimelineEventResponse(BaseModel):
    id: uuid.UUID
    incident_id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    actor_name: str | None = None
    event_type: str
    visibility: str
    summary: str
    body: str | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class IncidentCustomerUpdateResponse(BaseModel):
    id: uuid.UUID
    incident_id: uuid.UUID
    incident_reference: str
    incident_severity: str
    organization_id: uuid.UUID
    organization_name: str | None = None
    title: str
    body: str
    status_snapshot: str
    published_at: datetime


class IncidentSummaryResponse(BaseModel):
    id: uuid.UUID
    reference: str
    title: str
    severity: str
    status: str
    category: str
    affected_services: list[str]
    is_shared: bool
    detected_at: datetime
    resolved_at: datetime | None = None
    owner_user_id: uuid.UUID | None = None
    owner_name: str | None = None
    commander_user_id: uuid.UUID | None = None
    commander_name: str | None = None
    organization_count: int = 0
    linked_ticket_count: int = 0
    created_at: datetime
    updated_at: datetime


class IncidentDetailResponse(IncidentSummaryResponse):
    description: str
    impact_description: str | None = None
    mitigation_summary: str | None = None
    started_at: datetime | None = None
    mitigated_at: datetime | None = None
    closed_at: datetime | None = None
    created_by_user_id: uuid.UUID
    organizations: list[IncidentOrganizationResponse] = Field(default_factory=list)
    linked_tickets: list[IncidentLinkedTicketResponse] = Field(default_factory=list)
    linked_evidence: list[IncidentEvidenceLinkResponse] = Field(default_factory=list)
    timeline: list[IncidentTimelineEventResponse] = Field(default_factory=list)
    customer_updates: list[IncidentCustomerUpdateResponse] = Field(default_factory=list)
    linked_problem_ids: list[uuid.UUID] = Field(default_factory=list)
    post_incident_review: PostIncidentReviewResponse | None = None


class ProblemCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=10000)
    priority: TicketPriority = TicketPriority.NORMAL
    category: str = Field(default="software_defect", min_length=2, max_length=64)
    suspected_root_cause: str | None = Field(default=None, max_length=5000)
    workaround: str | None = Field(default=None, max_length=5000)
    owner_user_id: uuid.UUID | None = None


class ProblemUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=3, max_length=10000)
    priority: TicketPriority | None = None
    category: str | None = Field(default=None, min_length=2, max_length=64)
    suspected_root_cause: str | None = Field(default=None, max_length=5000)
    confirmed_root_cause: str | None = Field(default=None, max_length=5000)
    workaround: str | None = Field(default=None, max_length=5000)
    permanent_corrective_action: str | None = Field(default=None, max_length=5000)
    owner_user_id: uuid.UUID | None = None


class ProblemTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ProblemStatus
    justification: str | None = Field(default=None, min_length=3, max_length=2000)


class ProblemIncidentLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    incident_id: uuid.UUID


class ProblemTicketLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: uuid.UUID


class ProblemEvidenceLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: uuid.UUID


class ProblemTimelineEventResponse(BaseModel):
    id: uuid.UUID
    problem_id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    actor_name: str | None = None
    event_type: str
    summary: str
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ProblemLinkedIncidentResponse(BaseModel):
    incident_id: uuid.UUID
    reference: str
    title: str
    severity: str
    status: str
    linked_at: datetime


class ProblemSummaryResponse(BaseModel):
    id: uuid.UUID
    reference: str
    title: str
    status: str
    priority: str
    category: str
    has_confirmed_root_cause: bool
    has_workaround: bool
    owner_user_id: uuid.UUID | None = None
    owner_name: str | None = None
    linked_incident_count: int = 0
    linked_ticket_count: int = 0
    detected_at: datetime
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ProblemDetailResponse(ProblemSummaryResponse):
    description: str
    suspected_root_cause: str | None = None
    confirmed_root_cause: str | None = None
    root_cause_confirmed_at: datetime | None = None
    workaround: str | None = None
    permanent_corrective_action: str | None = None
    closed_at: datetime | None = None
    created_by_user_id: uuid.UUID
    linked_incidents: list[ProblemLinkedIncidentResponse] = Field(default_factory=list)
    linked_tickets: list[IncidentLinkedTicketResponse] = Field(default_factory=list)
    linked_evidence: list[IncidentEvidenceLinkResponse] = Field(default_factory=list)
    timeline: list[ProblemTimelineEventResponse] = Field(default_factory=list)


class PostIncidentReviewUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=5, max_length=10000)
    customer_service_impact: str = Field(min_length=3, max_length=5000)
    timeline_summary: str = Field(min_length=3, max_length=10000)
    detection_method: str = Field(min_length=2, max_length=160)
    root_cause: str | None = Field(default=None, max_length=5000)
    contributing_factors: str | None = Field(default=None, max_length=5000)
    what_went_well: str | None = Field(default=None, max_length=5000)
    what_went_poorly: str | None = Field(default=None, max_length=5000)


class PostIncidentReviewDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: str = Field(pattern="^(approved|rejected)$")
    review_notes: str | None = Field(default=None, max_length=2000)


class PostIncidentActionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=3000)
    owner_user_id: uuid.UUID | None = None
    target_date: date | None = None


class PostIncidentActionUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: CorrectiveActionStatus
    target_date: date | None = None


class PostIncidentActionResponse(BaseModel):
    id: uuid.UUID
    review_id: uuid.UUID
    title: str
    description: str | None = None
    owner_user_id: uuid.UUID | None = None
    owner_name: str | None = None
    target_date: date | None = None
    status: str
    created_at: datetime
    updated_at: datetime


class PostIncidentReviewResponse(BaseModel):
    id: uuid.UUID
    incident_id: uuid.UUID
    status: str
    summary: str
    customer_service_impact: str
    timeline_summary: str
    detection_method: str
    root_cause: str | None = None
    contributing_factors: str | None = None
    what_went_well: str | None = None
    what_went_poorly: str | None = None
    author_user_id: uuid.UUID
    reviewer_user_id: uuid.UUID | None = None
    submitted_at: datetime | None = None
    reviewed_at: datetime | None = None
    review_notes: str | None = None
    published_at: datetime | None = None
    published_by_user_id: uuid.UUID | None = None
    actions: list[PostIncidentActionResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
