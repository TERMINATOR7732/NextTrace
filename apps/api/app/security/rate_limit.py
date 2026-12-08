"""PostgreSQL-backed API abuse protection and rate limiting."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import extract_client_ip, get_app_settings, get_db
from app.core.config import Settings
from app.models.operations import ApiRateLimitBucket


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _hash_bucket_key(scope: str, route_group: str, identifier: str) -> str:
    digest = hashlib.sha256(f"{scope}:{route_group}:{identifier}".encode()).hexdigest()
    return f"{scope}:{route_group}:{digest[:48]}"


def enforce_rate_limit(
    db: Session,
    *,
    scope: str,
    route_group: str,
    identifier: str,
    limit: int,
    window_seconds: int,
    now: datetime | None = None,
) -> None:
    """Enforce a durable fixed-window rate limit using an isolated DB transaction."""
    ref_now = _ensure_utc(now or datetime.now(UTC))
    bucket_key = _hash_bucket_key(scope, route_group, identifier)

    for attempt in range(2):
        try:
            with Session(bind=db.get_bind(), autoflush=False, expire_on_commit=False) as rl_db:
                stmt = select(ApiRateLimitBucket).where(
                    ApiRateLimitBucket.bucket_key == bucket_key
                )
                if rl_db.get_bind().dialect.name == "postgresql":
                    stmt = stmt.with_for_update()

                bucket = rl_db.scalar(stmt)
                if bucket is None:
                    bucket = ApiRateLimitBucket(
                        bucket_key=bucket_key,
                        scope=scope,
                        route_group=route_group,
                        window_started_at=ref_now,
                        window_seconds=window_seconds,
                        request_count=1,
                        blocked_until=None,
                        updated_at=ref_now,
                    )
                    rl_db.add(bucket)
                    rl_db.commit()
                    return

                window_end = _ensure_utc(bucket.window_started_at) + timedelta(
                    seconds=window_seconds
                )
                if bucket.blocked_until is not None:
                    blocked_until = _ensure_utc(bucket.blocked_until)
                    if blocked_until > ref_now:
                        retry_after = max(1, math.ceil((blocked_until - ref_now).total_seconds()))
                        raise HTTPException(
                            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail="Rate limit exceeded. Please try again later.",
                            headers={"Retry-After": str(retry_after)},
                        )

                if ref_now >= window_end:
                    bucket.window_started_at = ref_now
                    bucket.window_seconds = window_seconds
                    bucket.request_count = 1
                    bucket.blocked_until = None
                    bucket.updated_at = ref_now
                    rl_db.commit()
                    return

                if bucket.request_count >= limit:
                    bucket.blocked_until = window_end
                    bucket.updated_at = ref_now
                    rl_db.commit()
                    retry_after = max(1, math.ceil((window_end - ref_now).total_seconds()))
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Rate limit exceeded. Please try again later.",
                        headers={"Retry-After": str(retry_after)},
                    )

                bucket.request_count += 1
                bucket.updated_at = ref_now
                rl_db.commit()
                return
        except IntegrityError:
            if attempt == 1:
                raise


def rate_limit_by_ip(
    *,
    route_group: str,
    limit_getter: Callable[[Settings], tuple[int, int]],
) -> Callable[..., None]:
    """FastAPI dependency enforcing IP-scoped rate limits (proxy headers ignored unless trusted)."""

    def _dependency(
        request: Request,
        db: Session = Depends(get_db),
        settings: Settings = Depends(get_app_settings),
    ) -> None:
        if not settings.rate_limit_enabled:
            return
        client_ip = extract_client_ip(request, settings) or "unknown"
        limit, window_seconds = limit_getter(settings)
        enforce_rate_limit(
            db,
            scope="ip",
            route_group=route_group,
            identifier=client_ip,
            limit=limit,
            window_seconds=window_seconds,
        )

    return _dependency


def enforce_authenticated_rate_limit(
    request: Request,
    db: Session,
    settings: Settings,
    *,
    route_group: str,
    user_id: object,
    organization_id: object | None = None,
    limit: int,
    window_seconds: int,
) -> None:
    """Enforce user-aware and optionally organization-aware rate limits."""
    if not settings.rate_limit_enabled:
        return
    del request
    enforce_rate_limit(
        db,
        scope="user",
        route_group=route_group,
        identifier=str(user_id),
        limit=limit,
        window_seconds=window_seconds,
    )
    if organization_id is not None:
        enforce_rate_limit(
            db,
            scope="organization",
            route_group=route_group,
            identifier=str(organization_id),
            limit=max(limit * 3, limit),
            window_seconds=window_seconds,
        )
