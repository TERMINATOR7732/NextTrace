"""SQLAlchemy models for M09 Incident, Problem, and Post-Incident Review management."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import (
    CorrectiveActionStatus,
    IncidentSeverity,
    IncidentStatus,
    PostIncidentReviewStatus,
    ProblemStatus,
    TicketMessageVisibility,
    TicketPriority,
)
from app.models.mixins import TimestampMixin, utc_now


class Incident(TimestampMixin, Base):
    """Operational incident affecting one or more services or organizations."""

    __tablename__ = "incidents"
    __table_args__ = (
        CheckConstraint(
            f"severity IN ('{IncidentSeverity.SEV1.value}', '{IncidentSeverity.SEV2.value}', "
            f"'{IncidentSeverity.SEV3.value}', '{IncidentSeverity.SEV4.value}')",
            name="severity_valid",
        ),
        CheckConstraint(
            f"status IN ('{IncidentStatus.DETECTED.value}', "
            f"'{IncidentStatus.INVESTIGATING.value}', '{IncidentStatus.IDENTIFIED.value}', "
            f"'{IncidentStatus.MITIGATING.value}', '{IncidentStatus.MONITORING.value}', "
            f"'{IncidentStatus.RESOLVED.value}', '{IncidentStatus.CLOSED.value}')",
            name="status_valid",
        ),
        Index("ix_incidents_status_severity", "status", "severity", "created_at"),
        Index("ix_incidents_owner", "owner_user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(
        String(16), nullable=False, default=IncidentSeverity.SEV3.value
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=IncidentStatus.DETECTED.value
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="availability")
    affected_services_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    impact_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    mitigation_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_shared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    mitigated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    commander_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    owner = relationship("User", foreign_keys=[owner_user_id])
    commander = relationship("User", foreign_keys=[commander_user_id])
    organizations = relationship(
        "IncidentOrganization", back_populates="incident", cascade="all, delete-orphan"
    )


class IncidentOrganization(Base):
    """Explicit audited association between an incident and an affected organization."""

    __tablename__ = "incident_organizations"
    __table_args__ = (
        UniqueConstraint("incident_id", "organization_id", name="uq_incident_org"),
        Index("ix_incident_orgs_org_id", "organization_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    added_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    incident = relationship("Incident", back_populates="organizations")
    organization = relationship("Organization")


class IncidentTicketLink(Base):
    """Audited association between an incident and a tenant-scoped customer ticket."""

    __tablename__ = "incident_ticket_links"
    __table_args__ = (
        Index("ix_incident_ticket_links_inc", "incident_id"),
        Index("ix_incident_ticket_links_org_ticket", "organization_id", "ticket_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False
    )
    linked_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    unlink_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    unlinked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    ticket = relationship("Ticket")


class IncidentEvidenceLink(Base):
    """Audited association between an incident and internal investigation evidence."""

    __tablename__ = "incident_evidence_links"
    __table_args__ = (
        UniqueConstraint("incident_id", "evidence_id", name="uq_incident_evidence"),
        Index("ix_incident_evidence_org", "organization_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("investigation_evidence.id", ondelete="CASCADE"),
        nullable=False,
    )
    linked_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    evidence = relationship("InvestigationEvidence")


class IncidentTimelineEvent(Base):
    """Append-only timeline for incident investigation and customer-visible updates."""

    __tablename__ = "incident_timeline_events"
    __table_args__ = (
        CheckConstraint(
            f"visibility IN ('{TicketMessageVisibility.INTERNAL_NOTE.value}', "
            f"'{TicketMessageVisibility.CUSTOMER_REPLY.value}')",
            name="visibility_valid",
        ),
        Index("ix_incident_timeline_inc_created", "incident_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    visibility: Mapped[str] = mapped_column(
        String(32), nullable=False, default=TicketMessageVisibility.INTERNAL_NOTE.value
    )
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    actor = relationship("User", foreign_keys=[actor_user_id])


class IncidentCustomerUpdate(Base):
    """Per-organization explicitly published customer-facing incident announcement."""

    __tablename__ = "incident_customer_updates"
    __table_args__ = (
        Index("ix_incident_cust_updates_org_pub", "organization_id", "published_at"),
        Index("ix_incident_cust_updates_inc", "incident_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    published_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    incident = relationship("Incident")


class Problem(TimestampMixin, Base):
    """Underlying cause or recurring operational pattern linked to incidents/tickets."""

    __tablename__ = "problems"
    __table_args__ = (
        CheckConstraint(
            f"status IN ('{ProblemStatus.NEW.value}', '{ProblemStatus.INVESTIGATING.value}', "
            f"'{ProblemStatus.ROOT_CAUSE_IDENTIFIED.value}', '{ProblemStatus.KNOWN_ERROR.value}', "
            f"'{ProblemStatus.FIX_IN_PROGRESS.value}', '{ProblemStatus.RESOLVED.value}', "
            f"'{ProblemStatus.CLOSED.value}')",
            name="status_valid",
        ),
        CheckConstraint(
            f"priority IN ('{TicketPriority.LOW.value}', '{TicketPriority.NORMAL.value}', "
            f"'{TicketPriority.HIGH.value}', '{TicketPriority.URGENT.value}')",
            name="priority_valid",
        ),
        Index("ix_problems_status_priority", "status", "priority", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ProblemStatus.NEW.value
    )
    priority: Mapped[str] = mapped_column(
        String(24), nullable=False, default=TicketPriority.NORMAL.value
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="software_defect")
    suspected_root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    root_cause_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    root_cause_confirmed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    workaround: Mapped[str | None] = mapped_column(Text, nullable=True)
    permanent_corrective_action: Mapped[str | None] = mapped_column(Text, nullable=True)

    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    owner = relationship("User", foreign_keys=[owner_user_id])


class ProblemIncidentLink(Base):
    """Association between a Problem and an Incident."""

    __tablename__ = "problem_incident_links"
    __table_args__ = (
        UniqueConstraint("problem_id", "incident_id", name="uq_problem_incident"),
        Index("ix_problem_incident_inc", "incident_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    problem_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("problems.id", ondelete="CASCADE"), nullable=False
    )
    incident_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    linked_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class ProblemTicketLink(Base):
    """Tenant-scoped association between a Problem and a Ticket."""

    __tablename__ = "problem_ticket_links"
    __table_args__ = (
        UniqueConstraint("problem_id", "ticket_id", name="uq_problem_ticket"),
        Index("ix_problem_ticket_org", "organization_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    problem_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("problems.id", ondelete="CASCADE"), nullable=False
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False
    )
    linked_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class ProblemEvidenceLink(Base):
    """Tenant-scoped association between a Problem and InvestigationEvidence."""

    __tablename__ = "problem_evidence_links"
    __table_args__ = (
        UniqueConstraint("problem_id", "evidence_id", name="uq_problem_evidence"),
        Index("ix_problem_evidence_org", "organization_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    problem_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("problems.id", ondelete="CASCADE"), nullable=False
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("investigation_evidence.id", ondelete="CASCADE"),
        nullable=False,
    )
    linked_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class ProblemTimelineEvent(Base):
    """Append-only timeline for problem investigation and root-cause analysis."""

    __tablename__ = "problem_timeline_events"
    __table_args__ = (
        Index("ix_problem_timeline_prob_created", "problem_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    problem_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("problems.id", ondelete="CASCADE"), nullable=False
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


class PostIncidentReview(TimestampMixin, Base):
    """Structured Post-Incident Review (PIR) with explicit approval and publication."""

    __tablename__ = "post_incident_reviews"
    __table_args__ = (
        UniqueConstraint("incident_id", name="uq_pir_incident_id"),
        CheckConstraint(
            f"status IN ('{PostIncidentReviewStatus.DRAFT.value}', "
            f"'{PostIncidentReviewStatus.IN_REVIEW.value}', "
            f"'{PostIncidentReviewStatus.APPROVED.value}', "
            f"'{PostIncidentReviewStatus.REJECTED.value}', "
            f"'{PostIncidentReviewStatus.PUBLISHED.value}')",
            name="status_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=PostIncidentReviewStatus.DRAFT.value
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    customer_service_impact: Mapped[str] = mapped_column(Text, nullable=False)
    timeline_summary: Mapped[str] = mapped_column(Text, nullable=False)
    detection_method: Mapped[str] = mapped_column(String(160), nullable=False)
    root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    contributing_factors: Mapped[str | None] = mapped_column(Text, nullable=True)
    what_went_well: Mapped[str | None] = mapped_column(Text, nullable=True)
    what_went_poorly: Mapped[str | None] = mapped_column(Text, nullable=True)

    author_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    reviewer_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    actions = relationship(
        "PostIncidentActionItem", back_populates="review", cascade="all, delete-orphan"
    )


class PostIncidentActionItem(TimestampMixin, Base):
    """Corrective or preventive action item tracked under a Post-Incident Review."""

    __tablename__ = "post_incident_action_items"
    __table_args__ = (
        CheckConstraint(
            f"status IN ('{CorrectiveActionStatus.OPEN.value}', "
            f"'{CorrectiveActionStatus.IN_PROGRESS.value}', "
            f"'{CorrectiveActionStatus.COMPLETED.value}', "
            f"'{CorrectiveActionStatus.CANCELLED.value}')",
            name="status_valid",
        ),
        Index("ix_pir_actions_review", "review_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    review_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("post_incident_reviews.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=CorrectiveActionStatus.OPEN.value
    )

    review = relationship("PostIncidentReview", back_populates="actions")
    owner = relationship("User", foreign_keys=[owner_user_id])
