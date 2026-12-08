"""Schemas for liveness, readiness, and internal operational health diagnostics."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

from app.schemas.notification import NotificationDeliveryHealthResponse


class HealthResponse(BaseModel):
    """Process liveness response (does not expose config, paths, or credentials)."""

    status: Literal["ok"]
    service: str


class DependencyStatus(BaseModel):
    """Readiness state of a single critical backend dependency."""

    status: Literal["ok", "not_configured", "unavailable"]


class ReadinessDependencies(BaseModel):
    """Critical dependencies checked before reporting API readiness."""

    database: DependencyStatus


class ReadinessResponse(BaseModel):
    """Service readiness response."""

    status: Literal["ready", "not_ready"]
    service: str
    dependencies: ReadinessDependencies


class WorkerHealthSummary(BaseModel):
    """Operational heartbeat summary for a background worker."""

    worker_name: str
    worker_instance_id: str
    worker_version: str
    status: str
    heartbeat_age_seconds: int
    is_stale: bool
    poll_interval_seconds: int
    batch_size: int
    last_started_at: datetime
    last_heartbeat_at: datetime
    last_success_at: datetime | None
    last_failure_at: datetime | None
    consecutive_failures: int
    last_error_code: str | None
    last_stats: dict[str, Any] | None


class SlaHealthSummary(BaseModel):
    """High-level SLA scheduler backlog and escalation counts."""

    active_instances: int
    breached_instances: int
    unacknowledged_escalations: int


class StorageHealthSummary(BaseModel):
    """Storage provider availability without leaking credentials or local paths."""

    provider: str
    status: Literal["ok", "not_configured", "unavailable"]


class OperationalHealthResponse(BaseModel):
    """Platform Admin operational diagnostics (never exposed to customers)."""

    service: str
    environment: str
    database: DependencyStatus
    storage: StorageHealthSummary
    workers: list[WorkerHealthSummary]
    notifications_queue: NotificationDeliveryHealthResponse
    sla_scheduler: SlaHealthSummary
    config_posture: dict[str, Any]
