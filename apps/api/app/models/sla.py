"""SQLAlchemy models for M08 SLA policies, business calendars, and escalations."""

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
    EscalationStatus,
    EscalationTargetType,
    SlaClockStatus,
    SlaMetric,
)
from app.models.mixins import TimestampMixin, utc_now


class BusinessCalendar(TimestampMixin, Base):
    """Organization-scoped business calendar with IANA timezone, intervals, and holidays."""

    __tablename__ = "business_calendars"
    __table_args__ = (
        Index("ix_business_calendars_org_active", "organization_id", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    working_days_json: Mapped[list[int]] = mapped_column(JSON, nullable=False)
    working_intervals_json: Mapped[list[dict[str, str]]] = mapped_column(JSON, nullable=False)
    holidays_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    exceptional_working_days_json: Mapped[dict[str, list[dict[str, str]]]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class EscalationPolicy(TimestampMixin, Base):
    """Organization-scoped escalation policy grouping ordered escalation levels."""

    __tablename__ = "escalation_policies"
    __table_args__ = (
        Index("ix_escalation_policies_org_active", "organization_id", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    levels = relationship(
        "EscalationLevel",
        back_populates="policy",
        order_by="EscalationLevel.level_order",
        cascade="all, delete-orphan",
    )


class EscalationLevel(TimestampMixin, Base):
    """Ordered escalation rule relative to an SLA deadline."""

    __tablename__ = "escalation_levels"
    __table_args__ = (
        UniqueConstraint("escalation_policy_id", "level_order", name="uq_esc_policy_level_order"),
        CheckConstraint(
            f"sla_metric IN ('{SlaMetric.FIRST_RESPONSE.value}', '{SlaMetric.RESOLUTION.value}')",
            name="sla_metric_valid",
        ),
        CheckConstraint(
            f"target_type IN ('{EscalationTargetType.ASSIGNED_PSE.value}', "
            f"'{EscalationTargetType.SUPPORT_MANAGER.value}', "
            f"'{EscalationTargetType.ORG_SUPPORT_LEAD.value}')",
            name="target_type_valid",
        ),
        Index("ix_escalation_levels_org_policy", "organization_id", "escalation_policy_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    escalation_policy_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("escalation_policies.id", ondelete="CASCADE"),
        nullable=False,
    )
    level_order: Mapped[int] = mapped_column(Integer, nullable=False)
    sla_metric: Mapped[str] = mapped_column(String(32), nullable=False)
    trigger_offset_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_role_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    require_acknowledgement: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    policy = relationship("EscalationPolicy", back_populates="levels")


class SlaPolicy(TimestampMixin, Base):
    """Organization-specific SLA policy with version tracking and target durations."""

    __tablename__ = "sla_policies"
    __table_args__ = (
        CheckConstraint("first_response_target_minutes > 0", name="first_resp_positive"),
        CheckConstraint("resolution_target_minutes > 0", name="resolution_positive"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_sla_policies_org_active", "organization_id", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    effective_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    priorities_json: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    categories_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    first_response_target_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    resolution_target_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    use_business_hours: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    business_calendar_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_calendars.id", ondelete="SET NULL"),
        nullable=True,
    )
    pause_on_waiting_on_customer: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    escalation_policy_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("escalation_policies.id", ondelete="SET NULL"),
        nullable=True,
    )

    business_calendar = relationship("BusinessCalendar")
    escalation_policy = relationship("EscalationPolicy")


class TicketSlaInstance(TimestampMixin, Base):
    """Persisted SLA clock state for a single support ticket."""

    __tablename__ = "ticket_sla_instances"
    __table_args__ = (
        UniqueConstraint("ticket_id", name="uq_ticket_sla_ticket_id"),
        CheckConstraint("accumulated_paused_seconds >= 0", name="paused_non_negative"),
        CheckConstraint(
            f"first_response_status IN ('{SlaClockStatus.ACTIVE.value}', "
            f"'{SlaClockStatus.PAUSED.value}', '{SlaClockStatus.MET.value}', "
            f"'{SlaClockStatus.BREACHED.value}')",
            name="first_resp_status_valid",
        ),
        CheckConstraint(
            f"resolution_status IN ('{SlaClockStatus.ACTIVE.value}', "
            f"'{SlaClockStatus.PAUSED.value}', '{SlaClockStatus.MET.value}', "
            f"'{SlaClockStatus.BREACHED.value}')",
            name="resolution_status_valid",
        ),
        Index("ix_ticket_sla_org_resp_deadline", "organization_id", "first_response_deadline_at"),
        Index("ix_ticket_sla_org_res_deadline", "organization_id", "resolution_deadline_at"),
        Index("ix_ticket_sla_active_scan", "first_response_status", "resolution_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
    )
    sla_policy_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sla_policies.id", ondelete="SET NULL"),
        nullable=True,
    )
    policy_name: Mapped[str] = mapped_column(String(120), nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    policy_snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    first_response_deadline_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    resolution_deadline_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    first_response_met_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolution_met_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    first_response_breached_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolution_breached_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    first_response_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=SlaClockStatus.ACTIVE.value
    )
    resolution_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=SlaClockStatus.ACTIVE.value
    )
    is_paused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accumulated_paused_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    ticket = relationship("Ticket")
    sla_policy = relationship("SlaPolicy")


class TicketSlaEvent(Base):
    """Append-only SLA and escalation audit history for a ticket."""

    __tablename__ = "ticket_sla_events"
    __table_args__ = (
        Index("ix_ticket_sla_events_org_ticket", "organization_id", "ticket_id", "created_at"),
        Index("ix_ticket_sla_events_instance", "ticket_sla_instance_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
    )
    ticket_sla_instance_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("ticket_sla_instances.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    actor = relationship("User", foreign_keys=[actor_user_id])


class TicketEscalation(TimestampMixin, Base):
    """Idempotent escalation record triggered for a specific SLA instance and level."""

    __tablename__ = "ticket_escalations"
    __table_args__ = (
        UniqueConstraint(
            "ticket_sla_instance_id",
            "escalation_level_id",
            name="uq_ticket_esc_instance_level",
        ),
        CheckConstraint(
            f"status IN ('{EscalationStatus.OPEN.value}', "
            f"'{EscalationStatus.ACKNOWLEDGED.value}', '{EscalationStatus.RESOLVED.value}')",
            name="status_valid",
        ),
        Index("ix_ticket_escalations_org_status", "organization_id", "status"),
        Index("ix_ticket_escalations_ticket", "ticket_id", "triggered_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
    )
    ticket_sla_instance_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("ticket_sla_instances.id", ondelete="CASCADE"),
        nullable=False,
    )
    escalation_level_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("escalation_levels.id", ondelete="RESTRICT"),
        nullable=False,
    )
    level_order: Mapped[int] = mapped_column(Integer, nullable=False)
    sla_metric: Mapped[str] = mapped_column(String(32), nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=EscalationStatus.OPEN.value
    )
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    acknowledged_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    ticket = relationship("Ticket")
    target_user = relationship("User", foreign_keys=[target_user_id])
    acknowledged_by = relationship("User", foreign_keys=[acknowledged_by_user_id])
    resolved_by = relationship("User", foreign_keys=[resolved_by_user_id])
