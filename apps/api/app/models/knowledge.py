"""SQLAlchemy models for M10 Knowledge Base & Runbook Management."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import (
    ArticleType,
    KnowledgePublicationStatus,
    KnowledgeVisibility,
    RunbookSessionStatus,
    RunbookStepExecutionStatus,
    RunbookStepType,
)
from app.models.mixins import TimestampMixin, utc_now


class KnowledgeArticle(TimestampMixin, Base):
    """Stable identity and metadata for a version-controlled Knowledge Base article."""

    __tablename__ = "knowledge_articles"
    __table_args__ = (
        CheckConstraint(
            f"article_type IN ('{ArticleType.TROUBLESHOOTING_GUIDE.value}', "
            f"'{ArticleType.TECHNICAL_REFERENCE.value}', '{ArticleType.KNOWN_ERROR.value}', "
            f"'{ArticleType.FAQ.value}', '{ArticleType.CONFIGURATION_GUIDE.value}', "
            f"'{ArticleType.RESOLUTION_GUIDE.value}', '{ArticleType.INTERNAL_PROCEDURE.value}')",
            name="article_type_valid",
        ),
        CheckConstraint(
            f"visibility IN ('{KnowledgeVisibility.INTERNAL_ONLY.value}', "
            f"'{KnowledgeVisibility.CUSTOMER_VISIBLE.value}', "
            f"'{KnowledgeVisibility.ORGANIZATION_RESTRICTED.value}')",
            name="visibility_valid",
        ),
        CheckConstraint(
            f"(visibility != '{KnowledgeVisibility.ORGANIZATION_RESTRICTED.value}') "
            "OR (organization_id IS NOT NULL)",
            name="org_restricted_requires_org",
        ),
        Index("ix_kb_articles_vis_cat", "visibility", "category", "is_archived"),
        Index("ix_kb_articles_org", "organization_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    article_type: Mapped[str] = mapped_column(String(40), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    product_service: Mapped[str | None] = mapped_column(String(120), nullable=True)
    visibility: Mapped[str] = mapped_column(
        String(32), nullable=False, default=KnowledgeVisibility.INTERNAL_ONLY.value
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    current_published_revision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    superseded_by_article_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("knowledge_articles.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    next_review_due_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    revisions = relationship(
        "KnowledgeArticleRevision",
        back_populates="article",
        cascade="all, delete-orphan",
        order_by="KnowledgeArticleRevision.version_number",
    )
    organization = relationship("Organization")


class KnowledgeArticleRevision(TimestampMixin, Base):
    """Immutable-once-published revision of a Knowledge Base article."""

    __tablename__ = "knowledge_article_revisions"
    __table_args__ = (
        UniqueConstraint("article_id", "version_number", name="uq_kb_article_rev_num"),
        CheckConstraint(
            f"status IN ('{KnowledgePublicationStatus.DRAFT.value}', "
            f"'{KnowledgePublicationStatus.IN_REVIEW.value}', "
            f"'{KnowledgePublicationStatus.APPROVED.value}', "
            f"'{KnowledgePublicationStatus.PUBLISHED.value}', "
            f"'{KnowledgePublicationStatus.ARCHIVED.value}', "
            f"'{KnowledgePublicationStatus.SUPERSEDED.value}')",
            name="status_valid",
        ),
        Index("ix_kb_revisions_article_status", "article_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    article_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("knowledge_articles.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    tags_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=KnowledgePublicationStatus.DRAFT.value
    )
    is_immutable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    author_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    reviewer_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    source_ticket_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tickets.id", ondelete="SET NULL"), nullable=True
    )

    article = relationship("KnowledgeArticle", back_populates="revisions")
    author = relationship("User", foreign_keys=[author_user_id])
    reviewer = relationship("User", foreign_keys=[reviewer_user_id])


class KnowledgeArticleEvent(Base):
    """Append-only audit trail for Knowledge Base article lifecycle events."""

    __tablename__ = "knowledge_article_events"
    __table_args__ = (
        Index("ix_kb_events_article_created", "article_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    article_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("knowledge_articles.id", ondelete="CASCADE"),
        nullable=False,
    )
    revision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("knowledge_article_revisions.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    actor = relationship("User", foreign_keys=[actor_user_id])


class KnowledgeArticleLink(Base):
    """Association between an article and a ticket, incident, problem, or related article."""

    __tablename__ = "knowledge_article_links"
    __table_args__ = (
        UniqueConstraint(
            "article_id", "target_type", "target_id", name="uq_kb_article_link_target"
        ),
        CheckConstraint(
            "target_type IN ('article', 'ticket', 'incident', 'problem')",
            name="target_type_valid",
        ),
        Index("ix_kb_links_target", "target_type", "target_id"),
        Index("ix_kb_links_org", "organization_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    article_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("knowledge_articles.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_type: Mapped[str] = mapped_column(String(24), nullable=False)
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    relationship_kind: Mapped[str] = mapped_column(String(48), nullable=False, default="related")
    linked_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class KnowledgeArticleFeedback(TimestampMixin, Base):
    """Per-user, per-revision usefulness feedback and outdated/incorrect content reports."""

    __tablename__ = "knowledge_article_feedback"
    __table_args__ = (
        UniqueConstraint("revision_id", "user_id", name="uq_kb_feedback_rev_user"),
        Index("ix_kb_feedback_article", "article_id"),
        Index("ix_kb_feedback_org", "organization_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    article_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("knowledge_articles.id", ondelete="CASCADE"),
        nullable=False,
    )
    revision_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("knowledge_article_revisions.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    is_helpful: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_outdated_report: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_incorrect_report: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    report_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Runbook(TimestampMixin, Base):
    """Stable identity for a controlled, internal-only operational runbook."""

    __tablename__ = "runbooks"
    __table_args__ = (
        Index("ix_runbooks_cat_archived", "category", "is_archived"),
        Index("ix_runbooks_org", "organization_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    product_service: Mapped[str | None] = mapped_column(String(120), nullable=True)
    severity_applicability: Mapped[str] = mapped_column(
        String(64), nullable=False, default="all"
    )
    required_permission: Mapped[str | None] = mapped_column(String(96), nullable=True)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    current_published_revision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    next_review_due_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    revisions = relationship(
        "RunbookRevision",
        back_populates="runbook",
        cascade="all, delete-orphan",
        order_by="RunbookRevision.version_number",
    )


class RunbookRevision(TimestampMixin, Base):
    """Immutable-once-published revision of a structured operational runbook."""

    __tablename__ = "runbook_revisions"
    __table_args__ = (
        UniqueConstraint("runbook_id", "version_number", name="uq_runbook_rev_num"),
        CheckConstraint(
            f"status IN ('{KnowledgePublicationStatus.DRAFT.value}', "
            f"'{KnowledgePublicationStatus.IN_REVIEW.value}', "
            f"'{KnowledgePublicationStatus.APPROVED.value}', "
            f"'{KnowledgePublicationStatus.PUBLISHED.value}', "
            f"'{KnowledgePublicationStatus.ARCHIVED.value}', "
            f"'{KnowledgePublicationStatus.SUPERSEDED.value}')",
            name="status_valid",
        ),
        Index("ix_runbook_revisions_rb_status", "runbook_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    runbook_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("runbooks.id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    preconditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    safety_warnings: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_rollback_guidance: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=KnowledgePublicationStatus.DRAFT.value
    )
    is_immutable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    author_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    reviewer_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    runbook = relationship("Runbook", back_populates="revisions")
    steps = relationship(
        "RunbookStep",
        back_populates="revision",
        cascade="all, delete-orphan",
        order_by="RunbookStep.step_order",
    )
    author = relationship("User", foreign_keys=[author_user_id])
    reviewer = relationship("User", foreign_keys=[reviewer_user_id])


class RunbookStep(Base):
    """Structured procedural step inside a RunbookRevision (never arbitrary shell execution)."""

    __tablename__ = "runbook_steps"
    __table_args__ = (
        UniqueConstraint("revision_id", "step_order", name="uq_runbook_step_order"),
        CheckConstraint(
            f"step_type IN ('{RunbookStepType.INSTRUCTION.value}', "
            f"'{RunbookStepType.CHECK.value}', '{RunbookStepType.DECISION.value}', "
            f"'{RunbookStepType.VALIDATION.value}', '{RunbookStepType.WARNING.value}', "
            f"'{RunbookStepType.APPROVAL_REQUIRED.value}', "
            f"'{RunbookStepType.MANUAL_ACTION.value}')",
            name="step_type_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    revision_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("runbook_revisions.id", ondelete="CASCADE"),
        nullable=False,
    )
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    step_type: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    instructions: Mapped[str] = mapped_column(Text, nullable=False)
    expected_result: Mapped[str | None] = mapped_column(Text, nullable=True)
    validation_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    diagnostic_capability_id: Mapped[str | None] = mapped_column(String(96), nullable=True)

    revision = relationship("RunbookRevision", back_populates="steps")


class RunbookEvent(Base):
    """Append-only audit trail for Runbook lifecycle events."""

    __tablename__ = "runbook_events"
    __table_args__ = (
        Index("ix_runbook_events_rb_created", "runbook_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    runbook_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("runbooks.id", ondelete="CASCADE"), nullable=False
    )
    revision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("runbook_revisions.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    actor = relationship("User", foreign_keys=[actor_user_id])


class RunbookLink(Base):
    """Association between a Runbook and a ticket, incident, problem, or article."""

    __tablename__ = "runbook_links"
    __table_args__ = (
        UniqueConstraint("runbook_id", "target_type", "target_id", name="uq_runbook_link_target"),
        CheckConstraint(
            "target_type IN ('article', 'ticket', 'incident', 'problem')",
            name="target_type_valid",
        ),
        Index("ix_runbook_links_target", "target_type", "target_id"),
        Index("ix_runbook_links_org", "organization_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    runbook_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("runbooks.id", ondelete="CASCADE"), nullable=False
    )
    target_type: Mapped[str] = mapped_column(String(24), nullable=False)
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    linked_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class RunbookExecutionSession(TimestampMixin, Base):
    """Controlled execution session pinned to a fixed RunbookRevision."""

    __tablename__ = "runbook_execution_sessions"
    __table_args__ = (
        CheckConstraint(
            f"status IN ('{RunbookSessionStatus.IN_PROGRESS.value}', "
            f"'{RunbookSessionStatus.COMPLETED.value}', '{RunbookSessionStatus.FAILED.value}', "
            f"'{RunbookSessionStatus.CANCELLED.value}', '{RunbookSessionStatus.ABANDONED.value}')",
            name="status_valid",
        ),
        Index("ix_rb_sessions_runbook", "runbook_id", "started_at"),
        Index("ix_rb_sessions_ticket", "ticket_id"),
        Index("ix_rb_sessions_org", "organization_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    runbook_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("runbooks.id", ondelete="CASCADE"), nullable=False
    )
    runbook_revision_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("runbook_revisions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tickets.id", ondelete="SET NULL"), nullable=True
    )
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    executed_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=RunbookSessionStatus.IN_PROGRESS.value
    )
    current_step_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    outcome_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    runbook = relationship("Runbook")
    revision = relationship("RunbookRevision")
    executor = relationship("User", foreign_keys=[executed_by_user_id])
    step_executions = relationship(
        "RunbookStepExecution",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="RunbookStepExecution.step_order",
    )


class RunbookStepExecution(TimestampMixin, Base):
    """Per-step execution record distinguishing user confirmation from system-verified checks."""

    __tablename__ = "runbook_step_executions"
    __table_args__ = (
        UniqueConstraint("session_id", "runbook_step_id", name="uq_rb_step_exec"),
        CheckConstraint(
            f"status IN ('{RunbookStepExecutionStatus.PENDING.value}', "
            f"'{RunbookStepExecutionStatus.COMPLETED.value}', "
            f"'{RunbookStepExecutionStatus.SKIPPED.value}', "
            f"'{RunbookStepExecutionStatus.FAILED.value}', "
            f"'{RunbookStepExecutionStatus.VALIDATED.value}')",
            name="status_valid",
        ),
        CheckConstraint(
            "validation_source IN ('none', 'user_confirmed', 'system_verified')",
            name="validation_source_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("runbook_execution_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    runbook_step_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("runbook_steps.id", ondelete="RESTRICT"), nullable=False
    )
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=RunbookStepExecutionStatus.PENDING.value
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    skip_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    validation_result: Mapped[str | None] = mapped_column(Text, nullable=True)
    validation_source: Mapped[str] = mapped_column(
        String(24), nullable=False, default="none"
    )
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    session = relationship("RunbookExecutionSession", back_populates="step_executions")
    step = relationship("RunbookStep")
