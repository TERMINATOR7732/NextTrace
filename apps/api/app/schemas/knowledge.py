"""Pydantic schemas for M10 Knowledge Base & Runbook Management."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    ArticleType,
    KnowledgePublicationStatus,
    KnowledgeVisibility,
    RunbookSessionStatus,
    RunbookStepExecutionStatus,
    RunbookStepType,
)

# ---------------------------------------------------------------------------
# Knowledge Article Schemas
# ---------------------------------------------------------------------------


class ArticleCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200)
    summary: str = Field(min_length=5, max_length=500)
    body: str = Field(min_length=10, max_length=50000)
    article_type: ArticleType = ArticleType.TROUBLESHOOTING_GUIDE
    category: str = Field(min_length=2, max_length=64)
    product_service: str | None = Field(default=None, max_length=120)
    tags: list[str] = Field(default_factory=list, max_length=20)
    visibility: KnowledgeVisibility = KnowledgeVisibility.INTERNAL_ONLY
    organization_id: uuid.UUID | None = None


class ArticleDraftUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=3, max_length=200)
    summary: str | None = Field(default=None, min_length=5, max_length=500)
    body: str | None = Field(default=None, min_length=10, max_length=50000)
    tags: list[str] | None = Field(default=None, max_length=20)
    category: str | None = Field(default=None, min_length=2, max_length=64)
    product_service: str | None = Field(default=None, max_length=120)


class ArticleReviewDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: str = Field(pattern="^(approved|rejected)$")
    review_notes: str | None = Field(default=None, max_length=2000)


class ArticlePublishRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm_customer_visible: bool = False


class ArticleSupersedeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    superseded_by_article_id: uuid.UUID


class ArticleLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_type: str = Field(pattern="^(article|ticket|incident|problem)$")
    target_id: uuid.UUID
    relationship_kind: str = Field(default="related", min_length=2, max_length=48)


class ArticleFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_helpful: bool
    reason: str | None = Field(default=None, max_length=500)
    is_outdated_report: bool = False
    is_incorrect_report: bool = False
    report_details: str | None = Field(default=None, max_length=2000)


class ArticleDraftFromTicketRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200)
    summary: str = Field(min_length=5, max_length=500)
    resolution_summary: str = Field(min_length=10, max_length=20000)
    article_type: ArticleType = ArticleType.RESOLUTION_GUIDE
    category: str = Field(default="resolution", min_length=2, max_length=64)
    tags: list[str] = Field(default_factory=list, max_length=20)
    visibility: KnowledgeVisibility = KnowledgeVisibility.INTERNAL_ONLY
    evidence_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)


class ArticleRevisionResponse(BaseModel):
    id: uuid.UUID
    article_id: uuid.UUID
    version_number: int
    title: str
    summary: str
    body: str
    tags: list[str]
    status: KnowledgePublicationStatus
    is_immutable: bool
    author_user_id: uuid.UUID
    author_name: str | None = None
    reviewer_user_id: uuid.UUID | None = None
    reviewer_name: str | None = None
    review_notes: str | None = None
    submitted_at: datetime | None = None
    reviewed_at: datetime | None = None
    published_at: datetime | None = None
    source_ticket_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class ArticleEventResponse(BaseModel):
    id: uuid.UUID
    article_id: uuid.UUID
    revision_id: uuid.UUID | None = None
    actor_user_id: uuid.UUID | None = None
    actor_name: str | None = None
    event_type: str
    summary: str
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ArticleLinkResponse(BaseModel):
    id: uuid.UUID
    article_id: uuid.UUID
    target_type: str
    target_id: uuid.UUID
    organization_id: uuid.UUID | None = None
    relationship_kind: str
    created_at: datetime


class ArticleFeedbackSummaryResponse(BaseModel):
    helpful_count: int
    not_helpful_count: int
    outdated_report_count: int
    incorrect_report_count: int


class ArticleSummaryResponse(BaseModel):
    id: uuid.UUID
    reference: str
    article_type: str
    category: str
    product_service: str | None = None
    visibility: str
    organization_id: uuid.UUID | None = None
    is_archived: bool
    superseded_by_article_id: uuid.UUID | None = None
    latest_version_number: int
    latest_status: str
    title: str
    summary: str
    tags: list[str]
    published_version_number: int | None = None
    last_reviewed_at: datetime | None = None
    next_review_due_at: datetime | None = None
    is_review_overdue: bool = False
    updated_at: datetime


class ArticleDetailResponse(ArticleSummaryResponse):
    current_published_revision_id: uuid.UUID | None = None
    revisions: list[ArticleRevisionResponse] = Field(default_factory=list)
    events: list[ArticleEventResponse] = Field(default_factory=list)
    links: list[ArticleLinkResponse] = Field(default_factory=list)
    feedback_summary: ArticleFeedbackSummaryResponse


class CustomerArticleSummaryResponse(BaseModel):
    id: uuid.UUID
    reference: str
    article_type: str
    category: str
    product_service: str | None = None
    version_number: int
    revision_id: uuid.UUID
    title: str
    summary: str
    tags: list[str]
    published_at: datetime | None = None


class CustomerArticleDetailResponse(CustomerArticleSummaryResponse):
    body: str
    helpful_count: int
    not_helpful_count: int


# ---------------------------------------------------------------------------
# Runbook & Execution Schemas
# ---------------------------------------------------------------------------


class RunbookStepInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_order: int = Field(ge=1, le=200)
    step_type: RunbookStepType
    title: str = Field(min_length=2, max_length=200)
    instructions: str = Field(min_length=3, max_length=10000)
    expected_result: str | None = Field(default=None, max_length=5000)
    validation_instructions: str | None = Field(default=None, max_length=5000)
    is_mandatory: bool = True
    diagnostic_capability_id: str | None = Field(default=None, max_length=96)


class RunbookCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5, max_length=10000)
    category: str = Field(min_length=2, max_length=64)
    product_service: str | None = Field(default=None, max_length=120)
    severity_applicability: str = Field(default="all", min_length=2, max_length=64)
    required_permission: str | None = Field(default=None, max_length=96)
    organization_id: uuid.UUID | None = None
    preconditions: str | None = Field(default=None, max_length=5000)
    safety_warnings: str | None = Field(default=None, max_length=5000)
    failure_rollback_guidance: str | None = Field(default=None, max_length=5000)
    steps: list[RunbookStepInput] = Field(min_length=1, max_length=50)


class RunbookDraftUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=5, max_length=10000)
    preconditions: str | None = Field(default=None, max_length=5000)
    safety_warnings: str | None = Field(default=None, max_length=5000)
    failure_rollback_guidance: str | None = Field(default=None, max_length=5000)
    steps: list[RunbookStepInput] | None = Field(default=None, min_length=1, max_length=50)


class RunbookLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_type: str = Field(pattern="^(article|ticket|incident|problem)$")
    target_id: uuid.UUID


class RunbookStepResponse(BaseModel):
    id: uuid.UUID
    step_order: int
    step_type: RunbookStepType
    title: str
    instructions: str
    expected_result: str | None = None
    validation_instructions: str | None = None
    is_mandatory: bool
    diagnostic_capability_id: str | None = None


class RunbookRevisionResponse(BaseModel):
    id: uuid.UUID
    runbook_id: uuid.UUID
    version_number: int
    title: str
    description: str
    preconditions: str | None = None
    safety_warnings: str | None = None
    failure_rollback_guidance: str | None = None
    status: KnowledgePublicationStatus
    is_immutable: bool
    author_user_id: uuid.UUID
    author_name: str | None = None
    reviewer_user_id: uuid.UUID | None = None
    reviewer_name: str | None = None
    review_notes: str | None = None
    submitted_at: datetime | None = None
    reviewed_at: datetime | None = None
    published_at: datetime | None = None
    steps: list[RunbookStepResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class RunbookSummaryResponse(BaseModel):
    id: uuid.UUID
    reference: str
    category: str
    product_service: str | None = None
    severity_applicability: str
    required_permission: str | None = None
    organization_id: uuid.UUID | None = None
    is_archived: bool
    latest_version_number: int
    latest_status: str
    title: str
    description: str
    published_version_number: int | None = None
    step_count: int = 0
    updated_at: datetime


class RunbookDetailResponse(RunbookSummaryResponse):
    current_published_revision_id: uuid.UUID | None = None
    revisions: list[RunbookRevisionResponse] = Field(default_factory=list)
    events: list[ArticleEventResponse] = Field(default_factory=list)


class RunbookSessionStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: uuid.UUID | None = None
    incident_id: uuid.UUID | None = None


class RunbookStepCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: str | None = Field(default=None, max_length=2000)


class RunbookStepSkipRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=1000)


class RunbookStepFailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    failure_reason: str = Field(min_length=3, max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)


class RunbookStepValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    validation_result: str = Field(min_length=2, max_length=2000)
    validation_source: str = Field(
        default="user_confirmed", pattern="^(user_confirmed|system_verified)$"
    )


class RunbookSessionCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=1000)


class RunbookSessionCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome_summary: str = Field(min_length=3, max_length=5000)


class RunbookStepExecutionResponse(BaseModel):
    id: uuid.UUID
    runbook_step_id: uuid.UUID
    step_order: int
    step_type: str
    title: str
    instructions: str
    expected_result: str | None = None
    validation_instructions: str | None = None
    is_mandatory: bool
    diagnostic_capability_id: str | None = None
    status: RunbookStepExecutionStatus
    notes: str | None = None
    skip_reason: str | None = None
    failure_reason: str | None = None
    user_confirmed_at: datetime | None = None
    validation_result: str | None = None
    validation_source: str
    validated_at: datetime | None = None


class RunbookSessionResponse(BaseModel):
    id: uuid.UUID
    runbook_id: uuid.UUID
    runbook_reference: str
    runbook_title: str
    runbook_revision_id: uuid.UUID
    runbook_version_number: int
    ticket_id: uuid.UUID | None = None
    incident_id: uuid.UUID | None = None
    organization_id: uuid.UUID | None = None
    executed_by_user_id: uuid.UUID
    executor_name: str | None = None
    status: RunbookSessionStatus
    current_step_order: int
    outcome_summary: str | None = None
    cancellation_reason: str | None = None
    started_at: datetime
    completed_at: datetime | None = None
    steps: list[RunbookStepExecutionResponse] = Field(default_factory=list)


class KnowledgeSuggestionItem(BaseModel):
    resource_type: str
    id: uuid.UUID
    reference: str
    title: str
    summary: str
    category: str
    product_service: str | None = None
    match_reasons: list[str]
    is_recommendation_only: bool = True


class TicketKnowledgeSuggestionsResponse(BaseModel):
    ticket_id: uuid.UUID
    suggested_articles: list[KnowledgeSuggestionItem]
    suggested_runbooks: list[KnowledgeSuggestionItem]
    linked_articles: list[ArticleSummaryResponse]
    linked_runbooks: list[RunbookSummaryResponse]
    execution_sessions: list[RunbookSessionResponse]
