"""Safe, non-destructive operational retention cleanup for expired transient records."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.auth import AuthLoginAttempt, UserSession
from app.models.operations import ApiRateLimitBucket


@dataclass(frozen=True)
class OperationalRetentionResult:
    """Summary of expired operational records eligible for or removed by retention."""

    dry_run: bool
    expired_sessions_count: int
    expired_login_buckets_count: int
    expired_rate_limit_buckets_count: int


def purge_expired_operational_records(
    session: Session,
    *,
    retention_days: int = 30,
    dry_run: bool = True,
    now: datetime | None = None,
) -> OperationalRetentionResult:
    """Prune only expired sessions and throttling/rate-limit buckets.

    Never deletes tickets, evidence, incidents, knowledge, audit logs, or customer attachments.
    """
    ref_now = now or datetime.now(UTC)
    session_cutoff = ref_now - timedelta(days=max(1, retention_days))

    expired_sessions = int(
        session.scalar(
            select(func.count(UserSession.id)).where(
                UserSession.absolute_expires_at < session_cutoff
            )
        )
        or 0
    )
    expired_login_buckets = int(
        session.scalar(
            select(func.count(AuthLoginAttempt.id)).where(
                AuthLoginAttempt.expires_at < ref_now
            )
        )
        or 0
    )
    rate_limit_cutoff = ref_now - timedelta(days=1)
    expired_rate_limits = int(
        session.scalar(
            select(func.count(ApiRateLimitBucket.bucket_key)).where(
                ApiRateLimitBucket.window_started_at < rate_limit_cutoff
            )
        )
        or 0
    )

    if not dry_run:
        session.execute(
            delete(UserSession).where(UserSession.absolute_expires_at < session_cutoff)
        )
        session.execute(delete(AuthLoginAttempt).where(AuthLoginAttempt.expires_at < ref_now))
        session.execute(
            delete(ApiRateLimitBucket).where(
                ApiRateLimitBucket.window_started_at < rate_limit_cutoff
            )
        )
        session.commit()

    return OperationalRetentionResult(
        dry_run=dry_run,
        expired_sessions_count=expired_sessions,
        expired_login_buckets_count=expired_login_buckets,
        expired_rate_limit_buckets_count=expired_rate_limits,
    )
