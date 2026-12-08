"""SQLAlchemy models for M14 worker heartbeats and PostgreSQL-backed API rate limiting."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, CheckConstraint, DateTime, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.mixins import utc_now


class WorkerHeartbeat(Base):
    """Platform-level operational heartbeat and last-run status for background workers."""

    __tablename__ = "worker_heartbeats"
    __table_args__ = (
        CheckConstraint(
            "status IN ('starting', 'running', 'stopping', 'stopped', 'degraded')",
            name="status_valid",
        ),
        CheckConstraint("poll_interval_seconds >= 1", name="poll_interval_positive"),
        CheckConstraint("batch_size >= 1", name="batch_size_positive"),
        CheckConstraint("consecutive_failures >= 0", name="failures_non_negative"),
    )

    worker_name: Mapped[str] = mapped_column(String(64), primary_key=True)
    worker_instance_id: Mapped[str] = mapped_column(String(128), nullable=False)
    worker_version: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="starting")
    host_name: Mapped[str] = mapped_column(String(128), nullable=False)
    process_id: Mapped[int] = mapped_column(Integer, nullable=False)
    poll_interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    batch_size: Mapped[int] = mapped_column(Integer, nullable=False)
    last_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    last_heartbeat_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    last_success_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_failure_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_stats_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class ApiRateLimitBucket(Base):
    """Durable, database-backed fixed-window rate limit counter bucket."""

    __tablename__ = "api_rate_limit_buckets"
    __table_args__ = (
        CheckConstraint(
            "scope IN ('ip', 'user', 'organization')",
            name="scope_valid",
        ),
        CheckConstraint("window_seconds >= 1", name="window_seconds_positive"),
        CheckConstraint("request_count >= 0", name="request_count_non_negative"),
        Index("ix_api_rate_limit_buckets_window_started", "window_started_at"),
    )

    bucket_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    scope: Mapped[str] = mapped_column(String(24), nullable=False)
    route_group: Mapped[str] = mapped_column(String(64), nullable=False)
    window_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    window_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    blocked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
