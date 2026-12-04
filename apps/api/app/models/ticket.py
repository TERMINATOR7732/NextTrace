"""SQLAlchemy models for customer support tickets and customer-visible ticket events."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import (
    CustomerTicketEventType,
    EvidenceCategory,
    EvidenceClassification,
    EvidenceVisibility,
    TicketActivityType,
    TicketActivityVisibility,
    TicketCategory,
    TicketImpact,
    TicketMessageVisibility,
    TicketPriority,
    TicketStatus,
)
from app.models.mixins import TimestampMixin, utc_now


class Ticket(TimestampMixin, Base):
    """Tenant-owned customer support ticket."""

    __tablename__ = "tickets"
    __table_args__ = (
        CheckConstraint(
            f"status IN ('{TicketStatus.NEW.value}', '{TicketStatus.OPEN.value}', "
            f"'{TicketStatus.IN_PROGRESS.value}', '{TicketStatus.WAITING_ON_CUSTOMER.value}', "
            f"'{TicketStatus.RESOLVED.value}', '{TicketStatus.CLOSED.value}')",
            name="status_valid",
        ),
        CheckConstraint(
            f"impact IN ('{TicketImpact.LOW.value}', '{TicketImpact.MEDIUM.value}', "
            f"'{TicketImpact.HIGH.value}', '{TicketImpact.CRITICAL.value}')",
            name="impact_valid",
        ),
        CheckConstraint(
            f"category IN ('{TicketCategory.BUG.value}', '{TicketCategory.CONFIGURATION.value}', "
            f"'{TicketCategory.PERFORMANCE.value}', '{TicketCategory.SECURITY.value}', "
            f"'{TicketCategory.INTEGRATION.value}', '{TicketCategory.QUESTION.value}')",
            name="category_valid",
        ),
        CheckConstraint(
            f"priority IN ('{TicketPriority.LOW.value}', '{TicketPriority.NORMAL.value}', "
            f"'{TicketPriority.HIGH.value}', '{TicketPriority.URGENT.value}')",
            name="priority_valid",
        ),
        Index("ix_tickets_org_created_at", "organization_id", "created_at"),
        Index("ix_tickets_org_status_created_at", "organization_id", "status", "created_at"),
        Index("ix_tickets_org_priority_created_at", "organization_id", "priority", "created_at"),
        Index("ix_tickets_org_updated_at", "organization_id", "updated_at"),
        Index(
            "ix_tickets_org_assignee_updated_at",
            "organization_id",
            "assigned_engineer_user_id",
            "updated_at",
        ),
        Index(
            "ix_tickets_org_product_updated_at",
            "organization_id",
            "product_service",
            "updated_at",
        ),
        Index("ix_tickets_assigned_engineer", "assigned_engineer_user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    product_service: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    impact: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=TicketStatus.NEW.value,
    )
    priority: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=TicketPriority.NORMAL.value,
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    assigned_engineer_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    organization = relationship("Organization")
    created_by = relationship("User", foreign_keys=[created_by_user_id])
    assigned_engineer = relationship("User", foreign_keys=[assigned_engineer_user_id])
    customer_events = relationship(
        "CustomerTicketEvent",
        back_populates="ticket",
        cascade="all, delete-orphan",
    )
    messages = relationship(
        "TicketMessage",
        back_populates="ticket",
        cascade="all, delete-orphan",
    )
    activity_events = relationship(
        "TicketActivityEvent",
        back_populates="ticket",
        cascade="all, delete-orphan",
    )


class CustomerTicketEvent(Base):
    """Append-only customer-visible ticket lifecycle events (isolated from internal notes)."""

    __tablename__ = "customer_ticket_events"
    __table_args__ = (
        CheckConstraint(
            f"event_type IN ('{CustomerTicketEventType.TICKET_CREATED.value}', "
            f"'{CustomerTicketEventType.STATUS_CHANGED.value}')",
            name="event_type_valid",
        ),
        Index("ix_customer_ticket_events_org_ticket", "organization_id", "ticket_id"),
        Index("ix_customer_ticket_events_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    summary: Mapped[str] = mapped_column(String(256), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    ticket = relationship("Ticket", back_populates="customer_events")


class TicketMessage(Base):
    """Ticket message separated explicitly by visibility (internal_note vs customer_reply)."""

    __tablename__ = "ticket_messages"
    __table_args__ = (
        CheckConstraint(
            f"visibility IN ('{TicketMessageVisibility.INTERNAL_NOTE.value}', "
            f"'{TicketMessageVisibility.CUSTOMER_REPLY.value}')",
            name="visibility_valid",
        ),
        Index(
            "ix_ticket_messages_org_ticket_created",
            "organization_id",
            "ticket_id",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
    )
    author_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    visibility: Mapped[str] = mapped_column(String(32), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    ticket = relationship("Ticket", back_populates="messages")
    author = relationship("User", foreign_keys=[author_user_id])


class TicketActivityEvent(Base):
    """Append-only controlled workflow activity timeline for tickets."""

    __tablename__ = "ticket_activity_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ("
            f"'{TicketActivityType.TICKET_CREATED.value}', "
            f"'{TicketActivityType.TICKET_ASSIGNED.value}', "
            f"'{TicketActivityType.TICKET_REASSIGNED.value}', "
            f"'{TicketActivityType.STATUS_CHANGED.value}', "
            f"'{TicketActivityType.PRIORITY_CHANGED.value}', "
            f"'{TicketActivityType.INTERNAL_NOTE_ADDED.value}', "
            f"'{TicketActivityType.CUSTOMER_REPLY_ADDED.value}', "
            f"'{TicketActivityType.TICKET_RESOLVED.value}', "
            f"'{TicketActivityType.TICKET_REOPENED.value}', "
            f"'{TicketActivityType.TICKET_CLOSED.value}', "
            f"'{TicketActivityType.EVIDENCE_ADDED.value}', "
            f"'{TicketActivityType.EVIDENCE_UPDATED.value}', "
            f"'{TicketActivityType.DIAGNOSTIC_JOB_CREATED.value}', "
            f"'{TicketActivityType.DIAGNOSTIC_JOB_COMPLETED.value}', "
            f"'{TicketActivityType.DIAGNOSTIC_JOB_FAILED.value}', "
            f"'{TicketActivityType.DIAGNOSTIC_JOB_CANCELLED.value}'"
            ")",
            name="event_type_valid",
        ),
        CheckConstraint(
            f"visibility IN ('{TicketActivityVisibility.INTERNAL_ONLY.value}', "
            f"'{TicketActivityVisibility.CUSTOMER_VISIBLE.value}')",
            name="visibility_valid",
        ),
        Index(
            "ix_ticket_activity_events_org_ticket_created",
            "organization_id",
            "ticket_id",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    visibility: Mapped[str] = mapped_column(String(32), nullable=False)
    summary: Mapped[str] = mapped_column(String(256), nullable=False)
    previous_value: Mapped[str | None] = mapped_column(String(120), nullable=True)
    new_value: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    ticket = relationship("Ticket", back_populates="activity_events")
    actor = relationship("User", foreign_keys=[actor_user_id])


class InvestigationEvidence(TimestampMixin, Base):
    """Tenant-scoped internal investigation evidence record (never exposed to customers)."""

    __tablename__ = "investigation_evidence"
    __table_args__ = (
        CheckConstraint(
            "category IN ("
            f"'{EvidenceCategory.OBSERVATION.value}', "
            f"'{EvidenceCategory.ERROR_MESSAGE.value}', "
            f"'{EvidenceCategory.CONFIGURATION_DETAIL.value}', "
            f"'{EvidenceCategory.API_SUMMARY.value}', "
            f"'{EvidenceCategory.LOG_EXCERPT.value}', "
            f"'{EvidenceCategory.REPRODUCTION_STEP.value}', "
            f"'{EvidenceCategory.ENVIRONMENT_DETAIL.value}', "
            f"'{EvidenceCategory.EXTERNAL_REFERENCE.value}'"
            ")",
            name="category_valid",
        ),
        CheckConstraint(
            "classification IN ("
            f"'{EvidenceClassification.RELEVANT.value}', "
            f"'{EvidenceClassification.INCONCLUSIVE.value}', "
            f"'{EvidenceClassification.NEEDS_FOLLOW_UP.value}'"
            ")",
            name="classification_valid",
        ),
        CheckConstraint(
            f"visibility IN ('{EvidenceVisibility.INTERNAL_ONLY.value}')",
            name="visibility_valid",
        ),
        Index(
            "ix_investigation_evidence_org_ticket_created",
            "organization_id",
            "ticket_id",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    classification: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EvidenceClassification.INCONCLUSIVE.value,
    )
    visibility: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EvidenceVisibility.INTERNAL_ONLY.value,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(String(2000), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_reference: Mapped[str | None] = mapped_column(String(256), nullable=True)
    metadata_json: Mapped[dict[str, str | int | float | bool] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    ticket = relationship("Ticket")
    created_by = relationship("User", foreign_keys=[created_by_user_id])
    updated_by = relationship("User", foreign_keys=[updated_by_user_id])
