"""Transactional outbox insertion, worker claiming, lease recovery, and retry delivery."""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.logging import get_correlation_id
from app.models.enums import (
    DeliveryAttemptOutcome,
    NotificationAudience,
    NotificationCategory,
    NotificationChannel,
    NotificationEventType,
    OutboxDeliveryState,
)
from app.models.mixins import utc_now
from app.models.notification import (
    Notification,
    NotificationDeliveryAttempt,
    NotificationOutbox,
    NotificationPreference,
)
from app.models.user import User
from app.notifications.policy import (
    EVENT_POLICY_MAP,
    resolve_notification_resource_path,
    verify_recipient_eligibility,
)
from app.notifications.providers import get_email_provider
from app.notifications.templates import (
    PAYLOAD_VERSION,
    build_notification_copy,
    render_email_message,
)

logger = logging.getLogger("app.notifications.outbox")


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=utc_now().tzinfo)
    return dt


def _get_effective_channel_allowance(
    session: Session,
    *,
    user_id: uuid.UUID,
    category: NotificationCategory,
    is_mandatory: bool,
    is_non_essential: bool,
    settings: Settings,
) -> tuple[bool, bool]:
    """Return (in_app_allowed, email_allowed) honoring mandatory overrides and defaults."""
    if is_mandatory:
        email_allowed = bool(
            settings.notification_email_enabled
            and settings.notification_email_provider != "disabled"
        )
        return True, email_allowed

    pref = session.scalar(
        select(NotificationPreference).where(
            NotificationPreference.user_id == user_id,
            NotificationPreference.category == category.value,
        )
    )
    if pref is None:
        in_app_allowed = True
        email_allowed = False
        non_essential_ok = True
    else:
        in_app_allowed = bool(pref.in_app_enabled)
        email_allowed = bool(pref.email_enabled)
        non_essential_ok = bool(pref.non_essential_enabled)

    if is_non_essential and not non_essential_ok:
        return False, False

    if (
        not settings.notification_email_enabled
        or settings.notification_email_provider == "disabled"
    ):
        email_allowed = False

    return in_app_allowed, email_allowed


def enqueue_notifications(
    session: Session,
    *,
    event_type: NotificationEventType,
    recipients: list[User],
    organization_id: uuid.UUID | None,
    resource_type: str,
    resource_id: uuid.UUID | None,
    dedup_key: str,
    template_vars: dict[str, Any],
    settings: Settings,
    event_id: uuid.UUID | None = None,
) -> int:
    """Insert transactional outbox entries inside the caller's DB transaction.

    Uses SAVEPOINT (`begin_nested`) so duplicate idempotency keys never abort the caller's
    business transaction.
    """
    policy = EVENT_POLICY_MAP[event_type]
    copy = build_notification_copy(event_type, template_vars)
    resolved_event_id = event_id or uuid.uuid4()
    corr_id = get_correlation_id()
    now = utc_now()
    enqueued = 0

    seen_ids: set[uuid.UUID] = set()
    for recipient in recipients:
        if recipient.id in seen_ids:
            continue
        seen_ids.add(recipient.id)

        eligible = verify_recipient_eligibility(
            session,
            user_id=recipient.id,
            audience=policy.audience,
            organization_id=organization_id,
            is_mandatory=policy.is_mandatory,
        )
        if eligible is None:
            continue

        in_app_ok, email_ok = _get_effective_channel_allowance(
            session,
            user_id=eligible.id,
            category=policy.category,
            is_mandatory=policy.is_mandatory,
            is_non_essential=policy.is_non_essential,
            settings=settings,
        )

        channels: list[NotificationChannel] = []
        if in_app_ok:
            channels.append(NotificationChannel.IN_APP)
        if email_ok:
            channels.append(NotificationChannel.EMAIL)

        if not channels:
            continue

        payload_json = {
            "title": copy.title,
            "safe_summary": copy.safe_summary,
            "resource_type": resource_type,
            "resource_id": str(resource_id) if resource_id else None,
            "is_mandatory": policy.is_mandatory,
            "is_non_essential": policy.is_non_essential,
        }
        idempotency_key = f"{event_type.value}:{dedup_key}"[:160]

        for channel in channels:
            try:
                with session.begin_nested():
                    session.add(
                        NotificationOutbox(
                            event_id=resolved_event_id,
                            organization_id=organization_id,
                            recipient_user_id=eligible.id,
                            audience=policy.audience.value,
                            event_type=event_type.value,
                            category=policy.category.value,
                            channel=channel.value,
                            payload_version=PAYLOAD_VERSION,
                            payload_json=payload_json,
                            idempotency_key=idempotency_key,
                            delivery_state=OutboxDeliveryState.PENDING.value,
                            attempt_count=0,
                            max_attempts=settings.notification_worker_max_attempts,
                            next_attempt_at=now,
                            correlation_id=corr_id,
                        )
                    )
                    session.flush()
                enqueued += 1
            except IntegrityError:
                # Duplicate event/recipient/channel idempotency key: safely ignore.
                continue

    return enqueued


def reclaim_expired_leases(session: Session, *, now: datetime | None = None) -> int:
    """Return expired processing leases back to FAILED so another worker can recover them."""
    ref_now = _ensure_utc(now or utc_now())
    stmt = select(NotificationOutbox).where(
        NotificationOutbox.delivery_state == OutboxDeliveryState.PROCESSING.value,
        NotificationOutbox.lease_expires_at.is_not(None),
        NotificationOutbox.lease_expires_at <= ref_now,
    )
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    expired = list(session.scalars(stmt).all())
    for item in expired:
        item.delivery_state = OutboxDeliveryState.FAILED.value
        item.lease_owner = None
        item.lease_expires_at = None
        item.last_error_code = "worker_lease_expired"
        item.next_attempt_at = ref_now
    if expired:
        session.flush()
    return len(expired)


def claim_outbox_batch(
    session: Session,
    *,
    worker_id: str,
    batch_size: int = 50,
    lease_seconds: int = 60,
    now: datetime | None = None,
) -> list[NotificationOutbox]:
    """Claim due pending/failed outbox items using FOR UPDATE SKIP LOCKED on PostgreSQL."""
    ref_now = _ensure_utc(now or utc_now())
    reclaim_expired_leases(session, now=ref_now)

    stmt = (
        select(NotificationOutbox)
        .where(
            NotificationOutbox.delivery_state.in_(
                [OutboxDeliveryState.PENDING.value, OutboxDeliveryState.FAILED.value]
            ),
            NotificationOutbox.next_attempt_at <= ref_now,
        )
        .order_by(NotificationOutbox.next_attempt_at.asc(), NotificationOutbox.created_at.asc())
        .limit(batch_size)
    )
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    claimed = list(session.scalars(stmt).all())
    lease_until = ref_now + timedelta(seconds=lease_seconds)
    for item in claimed:
        item.delivery_state = OutboxDeliveryState.PROCESSING.value
        item.lease_owner = worker_id
        item.lease_expires_at = lease_until
    session.flush()
    return claimed


def _compute_backoff_seconds(attempt_number: int) -> int:
    return int(min(3600, 30 * (2 ** max(0, attempt_number - 1))))


def process_outbox_item(
    session: Session,
    *,
    item: NotificationOutbox,
    settings: Settings,
    now: datetime | None = None,
) -> str:
    """Deliver one claimed outbox item idempotently, recording delivery attempts."""
    started = time.monotonic()
    ref_now = _ensure_utc(now or utc_now())
    item.attempt_count += 1

    payload = item.payload_json or {}
    is_mandatory = bool(payload.get("is_mandatory", False))
    is_non_essential = bool(payload.get("is_non_essential", False))
    resource_type = str(payload.get("resource_type") or "ticket")
    raw_resource_id = payload.get("resource_id")
    resource_id = uuid.UUID(str(raw_resource_id)) if raw_resource_id else None
    title = str(payload.get("title") or "Notification")[:200]
    safe_summary = str(payload.get("safe_summary") or "")[:500]

    # Re-verify recipient eligibility before delivery
    eligible_user = verify_recipient_eligibility(
        session,
        user_id=item.recipient_user_id,
        audience=NotificationAudience(item.audience),
        organization_id=item.organization_id,
        is_mandatory=is_mandatory,
    )
    if eligible_user is None:
        item.delivery_state = OutboxDeliveryState.CANCELLED.value
        item.last_error_code = "recipient_ineligible"
        item.lease_owner = None
        item.lease_expires_at = None
        item.completed_at = ref_now
        session.add(
            NotificationDeliveryAttempt(
                outbox_id=item.id,
                organization_id=item.organization_id,
                attempt_number=item.attempt_count,
                channel=item.channel,
                provider_name=item.channel,
                outcome=DeliveryAttemptOutcome.CANCELLED.value,
                safe_error_code="recipient_ineligible",
                duration_ms=int((time.monotonic() - started) * 1000),
            )
        )
        return OutboxDeliveryState.CANCELLED.value

    in_app_ok, email_ok = _get_effective_channel_allowance(
        session,
        user_id=eligible_user.id,
        category=NotificationCategory(item.category),
        is_mandatory=is_mandatory,
        is_non_essential=is_non_essential,
        settings=settings,
    )

    if item.channel == NotificationChannel.IN_APP.value:
        if not in_app_ok:
            item.delivery_state = OutboxDeliveryState.CANCELLED.value
            item.last_error_code = "preference_disabled"
            item.lease_owner = None
            item.lease_expires_at = None
            item.completed_at = ref_now
            session.add(
                NotificationDeliveryAttempt(
                    outbox_id=item.id,
                    organization_id=item.organization_id,
                    attempt_number=item.attempt_count,
                    channel=item.channel,
                    provider_name="in_app",
                    outcome=DeliveryAttemptOutcome.CANCELLED.value,
                    safe_error_code="preference_disabled",
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
            )
            return OutboxDeliveryState.CANCELLED.value

        try:
            with session.begin_nested():
                session.add(
                    Notification(
                        recipient_user_id=eligible_user.id,
                        organization_id=item.organization_id,
                        audience=item.audience,
                        event_type=item.event_type,
                        category=item.category,
                        channel=item.channel,
                        title=title,
                        safe_summary=safe_summary,
                        resource_type=resource_type,
                        resource_id=resource_id,
                        is_mandatory=is_mandatory,
                        idempotency_key=item.idempotency_key,
                    )
                )
                session.flush()
        except IntegrityError:
            # Already persisted by an earlier run; treat as idempotently delivered.
            pass

        item.delivery_state = OutboxDeliveryState.DELIVERED.value
        item.last_error_code = None
        item.lease_owner = None
        item.lease_expires_at = None
        item.completed_at = ref_now
        session.add(
            NotificationDeliveryAttempt(
                outbox_id=item.id,
                organization_id=item.organization_id,
                attempt_number=item.attempt_count,
                channel=item.channel,
                provider_name="in_app",
                outcome=DeliveryAttemptOutcome.DELIVERED.value,
                safe_error_code=None,
                duration_ms=int((time.monotonic() - started) * 1000),
            )
        )
        return OutboxDeliveryState.DELIVERED.value

    # Email channel
    if not email_ok:
        item.delivery_state = OutboxDeliveryState.CANCELLED.value
        item.last_error_code = "email_disabled"
        item.lease_owner = None
        item.lease_expires_at = None
        item.completed_at = ref_now
        session.add(
            NotificationDeliveryAttempt(
                outbox_id=item.id,
                organization_id=item.organization_id,
                attempt_number=item.attempt_count,
                channel=item.channel,
                provider_name=settings.notification_email_provider,
                outcome=DeliveryAttemptOutcome.CANCELLED.value,
                safe_error_code="email_disabled",
                duration_ms=int((time.monotonic() - started) * 1000),
            )
        )
        return OutboxDeliveryState.CANCELLED.value

    provider = get_email_provider(settings)
    resource_path = resolve_notification_resource_path(
        audience=item.audience,
        resource_type=resource_type,
        resource_id=resource_id,
    )
    subject, html_body, text_body = render_email_message(
        title=title,
        safe_summary=safe_summary,
        resource_path=resource_path,
    )
    result = provider.deliver(
        to_email=eligible_user.email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
    )
    duration_ms = int((time.monotonic() - started) * 1000)

    session.add(
        NotificationDeliveryAttempt(
            outbox_id=item.id,
            organization_id=item.organization_id,
            attempt_number=item.attempt_count,
            channel=item.channel,
            provider_name=result.provider_name,
            outcome=result.outcome.value,
            safe_error_code=result.safe_error_code,
            duration_ms=duration_ms,
        )
    )

    if result.outcome in (DeliveryAttemptOutcome.DELIVERED, DeliveryAttemptOutcome.ACCEPTED):
        item.delivery_state = OutboxDeliveryState.DELIVERED.value
        item.last_error_code = None
        item.lease_owner = None
        item.lease_expires_at = None
        item.completed_at = ref_now
        return OutboxDeliveryState.DELIVERED.value

    if result.outcome == DeliveryAttemptOutcome.CANCELLED:
        item.delivery_state = OutboxDeliveryState.CANCELLED.value
        item.last_error_code = result.safe_error_code
        item.lease_owner = None
        item.lease_expires_at = None
        item.completed_at = ref_now
        return OutboxDeliveryState.CANCELLED.value

    # Retryable failure with bounded exponential backoff
    item.last_error_code = result.safe_error_code or "delivery_failed"
    item.lease_owner = None
    item.lease_expires_at = None
    if item.attempt_count >= item.max_attempts:
        item.delivery_state = OutboxDeliveryState.PERMANENTLY_FAILED.value
        item.completed_at = ref_now
        return OutboxDeliveryState.PERMANENTLY_FAILED.value

    item.delivery_state = OutboxDeliveryState.FAILED.value
    item.next_attempt_at = ref_now + timedelta(
        seconds=_compute_backoff_seconds(item.attempt_count)
    )
    return OutboxDeliveryState.FAILED.value


def process_outbox_batch(
    session: Session,
    *,
    settings: Settings,
    worker_id: str,
    batch_size: int = 50,
    lease_seconds: int = 60,
    now: datetime | None = None,
) -> dict[str, int]:
    """Claim and deliver one bounded batch of outbox notifications."""
    ref_now = _ensure_utc(now or utc_now())
    claimed = claim_outbox_batch(
        session,
        worker_id=worker_id,
        batch_size=batch_size,
        lease_seconds=lease_seconds,
        now=ref_now,
    )
    stats = {
        "claimed": len(claimed),
        "delivered": 0,
        "failed": 0,
        "cancelled": 0,
        "permanently_failed": 0,
    }
    for item in claimed:
        outcome = process_outbox_item(session, item=item, settings=settings, now=ref_now)
        if outcome in stats:
            stats[outcome] += 1
    session.commit()
    return stats
