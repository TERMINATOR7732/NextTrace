"""SQLAlchemy models for enrolled local diagnostic agents, enrollment codes, and job envelopes."""

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import AgentDeviceStatus, AgentJobStatus
from app.models.mixins import TimestampMixin, utc_now


class AgentEnrollmentCode(Base):
    """Single-use, time-limited pairing code for enrolling an internal diagnostic agent."""

    __tablename__ = "agent_enrollment_codes"
    __table_args__ = (
        Index("ix_agent_enrollment_codes_creator", "created_by_user_id", "created_at"),
        Index("ix_agent_enrollment_codes_expires_at", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    code_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    device_name_hint: Mapped[str | None] = mapped_column(String(120), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    used_by_device_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    created_by = relationship("User", foreign_keys=[created_by_user_id])
    revoked_by = relationship("User", foreign_keys=[revoked_by_user_id])


class DiagnosticAgentDevice(TimestampMixin, Base):
    """Registered local diagnostic agent bound to an internal support engineer."""

    __tablename__ = "diagnostic_agent_devices"
    __table_args__ = (
        CheckConstraint(
            f"status IN ('{AgentDeviceStatus.ACTIVE.value}', '{AgentDeviceStatus.REVOKED.value}')",
            name="status_valid",
        ),
        Index("ix_agent_devices_owner_status", "owner_user_id", "status"),
        Index("ix_agent_devices_status_last_seen", "status", "last_seen_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    device_name: Mapped[str] = mapped_column(String(120), nullable=False)
    credential_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=AgentDeviceStatus.ACTIVE.value,
    )
    agent_version: Mapped[str] = mapped_column(String(40), nullable=False)
    os_family: Mapped[str] = mapped_column(String(40), nullable=False)
    os_version: Mapped[str] = mapped_column(String(120), nullable=False)
    capabilities_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    health_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    credential_rotated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    owner = relationship("User", foreign_keys=[owner_user_id])
    revoked_by = relationship("User", foreign_keys=[revoked_by_user_id])


class DiagnosticAgentJob(Base):
    """Tenant-scoped diagnostic job protocol and execution record."""

    __tablename__ = "diagnostic_agent_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ("
            f"'{AgentJobStatus.PENDING.value}', '{AgentJobStatus.QUEUED.value}', "
            f"'{AgentJobStatus.CLAIMED.value}', '{AgentJobStatus.VALIDATING.value}', "
            f"'{AgentJobStatus.RUNNING.value}', '{AgentJobStatus.DELIVERED.value}', "
            f"'{AgentJobStatus.SUCCEEDED.value}', '{AgentJobStatus.FAILED.value}', "
            f"'{AgentJobStatus.EXPIRED.value}', '{AgentJobStatus.REJECTED.value}', "
            f"'{AgentJobStatus.TIMED_OUT.value}', '{AgentJobStatus.CANCELLED.value}', "
            f"'{AgentJobStatus.SANDBOX_UNAVAILABLE.value}'"
            ")",
            name="status_valid",
        ),
        Index("ix_agent_jobs_org_ticket", "organization_id", "ticket_id"),
        Index("ix_agent_jobs_device_status_expires", "device_id", "status", "expires_at"),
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
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("diagnostic_agent_devices.id", ondelete="CASCADE"),
        nullable=False,
    )
    issued_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    capability_id: Mapped[str] = mapped_column(String(80), nullable=False)
    capability_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=AgentJobStatus.QUEUED.value,
    )
    protocol_version: Mapped[str] = mapped_column(String(16), nullable=False, default="1.0")
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    nonce: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    parameters_json: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False, default=dict)
    target_policy_json: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    result_json: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("investigation_evidence.id", ondelete="SET NULL"),
        nullable=True,
    )
    sandbox_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    image_digest: Mapped[str | None] = mapped_column(String(128), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    device = relationship("DiagnosticAgentDevice")
    issued_by = relationship("User", foreign_keys=[issued_by_user_id])


class OrganizationDiagnosticTargetPolicy(TimestampMixin, Base):
    """Admin-controlled allowlist of private/internal diagnostic targets per organization."""

    __tablename__ = "organization_diagnostic_target_policies"
    __table_args__ = (
        Index("ix_org_diag_target_org_host", "organization_id", "allowed_hostname", unique=True),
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
    allowed_hostname: Mapped[str] = mapped_column(String(255), nullable=False)
    allowed_ports_json: Mapped[list[int]] = mapped_column(JSON, nullable=False, default=list)
    allow_private_network: Mapped[bool] = mapped_column(nullable=False, default=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
