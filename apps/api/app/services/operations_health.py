"""Internal Platform Admin operational health diagnostics service (M14)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.database.session import check_database_connection
from app.models.enums import SlaClockStatus
from app.models.operations import WorkerHeartbeat
from app.models.sla import TicketEscalation, TicketSlaInstance
from app.schemas.health import (
    DependencyStatus,
    OperationalHealthResponse,
    SlaHealthSummary,
    StorageHealthSummary,
    WorkerHealthSummary,
)
from app.services.notification import get_notification_delivery_health
from app.storage.factory import get_storage_provider


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def get_operational_health(
    db: Session,
    *,
    settings: Settings,
    now: datetime | None = None,
) -> OperationalHealthResponse:
    """Aggregate safe operational diagnostics for Platform Admin users."""
    ref_now = _ensure_utc(now or datetime.now(UTC))

    _, db_state = check_database_connection(settings)
    db_status: Literal["ok", "not_configured", "unavailable"] = (
        "ok"
        if db_state == "ok"
        else ("not_configured" if db_state == "not_configured" else "unavailable")
    )

    storage_provider = get_storage_provider(settings)
    _, raw_storage_status = storage_provider.check_availability()
    storage_status: Literal["ok", "not_configured", "unavailable"] = (
        "ok"
        if raw_storage_status == "ok"
        else ("not_configured" if raw_storage_status == "not_configured" else "unavailable")
    )

    heartbeat_rows = list(
        db.scalars(select(WorkerHeartbeat).order_by(WorkerHeartbeat.worker_name.asc())).all()
    )
    workers: list[WorkerHealthSummary] = []
    for row in heartbeat_rows:
        hb_at = _ensure_utc(row.last_heartbeat_at)
        age = max(0, int((ref_now - hb_at).total_seconds()))
        stale_threshold = max(
            settings.worker_heartbeat_stale_seconds, row.poll_interval_seconds * 3
        )
        workers.append(
            WorkerHealthSummary(
                worker_name=row.worker_name,
                worker_instance_id=row.worker_instance_id,
                worker_version=row.worker_version,
                status=row.status,
                heartbeat_age_seconds=age,
                is_stale=age > stale_threshold,
                poll_interval_seconds=row.poll_interval_seconds,
                batch_size=row.batch_size,
                last_started_at=_ensure_utc(row.last_started_at),
                last_heartbeat_at=hb_at,
                last_success_at=_ensure_utc(row.last_success_at) if row.last_success_at else None,
                last_failure_at=_ensure_utc(row.last_failure_at) if row.last_failure_at else None,
                consecutive_failures=row.consecutive_failures,
                last_error_code=row.last_error_code,
                last_stats=row.last_stats_json,
            )
        )

    notif_health = get_notification_delivery_health(db, settings=settings)
    active_sla = int(
        db.scalar(
            select(func.count(TicketSlaInstance.id)).where(
                or_(
                    TicketSlaInstance.first_response_status == SlaClockStatus.ACTIVE.value,
                    TicketSlaInstance.resolution_status == SlaClockStatus.ACTIVE.value,
                )
            )
        )
        or 0
    )
    breached_sla = int(
        db.scalar(
            select(func.count(TicketSlaInstance.id)).where(
                or_(
                    TicketSlaInstance.first_response_status == SlaClockStatus.BREACHED.value,
                    TicketSlaInstance.resolution_status == SlaClockStatus.BREACHED.value,
                )
            )
        )
        or 0
    )
    unack_escalations = int(
        db.scalar(
            select(func.count(TicketEscalation.id)).where(
                TicketEscalation.acknowledged_at.is_(None)
            )
        )
        or 0
    )

    return OperationalHealthResponse(
        service=settings.app_name,
        environment=settings.app_env,
        database=DependencyStatus(status=db_status),
        storage=StorageHealthSummary(
            provider=storage_provider.provider_name,
            status=storage_status,
        ),
        workers=workers,
        notifications_queue=notif_health,
        sla_scheduler=SlaHealthSummary(
            active_instances=active_sla,
            breached_instances=breached_sla,
            unacknowledged_escalations=unack_escalations,
        ),
        config_posture=settings.safe_diagnostics_summary(),
    )
