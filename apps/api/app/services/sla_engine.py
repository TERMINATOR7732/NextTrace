"""SLA clock lifecycle, recalculation, and idempotent escalation evaluation engine."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.logging import get_correlation_id
from app.models.enums import (
    AccountStatus,
    AccountType,
    EscalationStatus,
    EscalationTargetType,
    NotificationEventType,
    RoleKey,
    SlaClockStatus,
    SlaEventType,
    SlaMetric,
    TicketMessageVisibility,
    TicketStatus,
)
from app.models.mixins import utc_now
from app.models.role import Role, UserGlobalRole
from app.models.sla import (
    BusinessCalendar,
    EscalationLevel,
    SlaPolicy,
    TicketEscalation,
    TicketSlaEvent,
    TicketSlaInstance,
)
from app.models.ticket import Ticket, TicketMessage
from app.models.user import User
from app.services.notification import emit_escalation_notification, emit_sla_event_notification
from app.services.sla_calculator import (
    advance_business_seconds,
    business_seconds_between,
    calculate_sla_deadline,
    calendar_from_snapshot,
    ensure_utc,
)

ClockFn = Callable[[], datetime]

_QUALIFYING_RESOLUTION_STATUSES = frozenset(
    {TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value}
)


def _calendar_to_snapshot(cal: BusinessCalendar | None) -> dict[str, Any] | None:
    if cal is None:
        return None
    return {
        "id": str(cal.id),
        "name": cal.name,
        "timezone": cal.timezone,
        "working_days": list(cal.working_days_json),
        "working_intervals": list(cal.working_intervals_json),
        "holidays": list(cal.holidays_json),
        "exceptional_working_days": dict(cal.exceptional_working_days_json),
    }


def _policy_to_snapshot(policy: SlaPolicy) -> dict[str, Any]:
    return {
        "policy_id": str(policy.id),
        "name": policy.name,
        "version": policy.version,
        "first_response_target_minutes": policy.first_response_target_minutes,
        "resolution_target_minutes": policy.resolution_target_minutes,
        "use_business_hours": policy.use_business_hours,
        "pause_on_waiting_on_customer": policy.pause_on_waiting_on_customer,
        "escalation_policy_id": (
            str(policy.escalation_policy_id) if policy.escalation_policy_id else None
        ),
        "calendar": _calendar_to_snapshot(policy.business_calendar),
    }


def find_matching_sla_policy(
    session: Session,
    *,
    organization_id: uuid.UUID,
    priority: str,
    category: str,
    now: datetime,
) -> SlaPolicy | None:
    """Find the most specific active SLA policy for an org, priority, and category."""
    stmt = (
        select(SlaPolicy)
        .options(joinedload(SlaPolicy.business_calendar))
        .where(
            SlaPolicy.organization_id == organization_id,
            SlaPolicy.is_active.is_(True),
        )
        .order_by(SlaPolicy.updated_at.desc(), SlaPolicy.created_at.desc())
    )
    candidates = list(session.scalars(stmt).all())
    now_utc = ensure_utc(now)
    for policy in candidates:
        if ensure_utc(policy.effective_from) > now_utc:
            continue
        if policy.effective_until is not None and ensure_utc(policy.effective_until) <= now_utc:
            continue
        if priority not in (policy.priorities_json or []):
            continue
        if policy.categories_json and category not in policy.categories_json:
            continue
        return policy
    return None


def _record_sla_event(
    session: Session,
    *,
    instance: TicketSlaInstance,
    event_type: SlaEventType,
    summary: str,
    actor_user_id: uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
    now: datetime,
) -> None:
    session.add(
        TicketSlaEvent(
            organization_id=instance.organization_id,
            ticket_id=instance.ticket_id,
            ticket_sla_instance_id=instance.id,
            actor_user_id=actor_user_id,
            event_type=event_type.value,
            summary=summary[:255],
            metadata_json=metadata or {},
            created_at=now,
        )
    )


def apply_sla_to_ticket(
    session: Session,
    *,
    ticket: Ticket,
    actor_user_id: uuid.UUID | None = None,
    clock: ClockFn = utc_now,
) -> TicketSlaInstance | None:
    """Attach an initial SLA instance to a newly created ticket if a matching policy exists."""
    now = ensure_utc(clock())
    policy = find_matching_sla_policy(
        session,
        organization_id=ticket.organization_id,
        priority=ticket.priority,
        category=ticket.category,
        now=now,
    )
    if policy is None:
        return None

    snapshot = _policy_to_snapshot(policy)
    cal_spec = calendar_from_snapshot(snapshot)
    start_ts = ensure_utc(ticket.created_at) if ticket.created_at else now

    resp_deadline = calculate_sla_deadline(
        start_utc=start_ts,
        target_minutes=policy.first_response_target_minutes,
        use_business_hours=policy.use_business_hours,
        calendar=cal_spec,
    )
    res_deadline = calculate_sla_deadline(
        start_utc=start_ts,
        target_minutes=policy.resolution_target_minutes,
        use_business_hours=policy.use_business_hours,
        calendar=cal_spec,
    )

    instance = TicketSlaInstance(
        organization_id=ticket.organization_id,
        ticket_id=ticket.id,
        sla_policy_id=policy.id,
        policy_name=policy.name,
        policy_version=policy.version,
        policy_snapshot_json=snapshot,
        first_response_deadline_at=resp_deadline,
        resolution_deadline_at=res_deadline,
        first_response_status=SlaClockStatus.ACTIVE.value,
        resolution_status=SlaClockStatus.ACTIVE.value,
        last_calculated_at=now,
    )
    session.add(instance)
    session.flush()

    _record_sla_event(
        session,
        instance=instance,
        event_type=SlaEventType.POLICY_APPLIED,
        summary=f"Applied SLA policy '{policy.name}' (v{policy.version}).",
        actor_user_id=actor_user_id,
        metadata={
            "policy_id": str(policy.id),
            "policy_version": policy.version,
            "first_response_deadline_at": resp_deadline.isoformat(),
            "resolution_deadline_at": res_deadline.isoformat(),
        },
        now=now,
    )
    return instance


def _get_ticket_sla_instance(
    session: Session, *, ticket_id: uuid.UUID
) -> TicketSlaInstance | None:
    return session.scalar(
        select(TicketSlaInstance).where(TicketSlaInstance.ticket_id == ticket_id)
    )


def handle_internal_public_reply(
    session: Session,
    *,
    ticket: Ticket,
    message: TicketMessage,
    actor: User,
    clock: ClockFn = utc_now,
) -> None:
    """Satisfy first-response SLA only on a qualifying public reply by an active internal user."""
    if message.visibility != TicketMessageVisibility.CUSTOMER_REPLY.value:
        return
    if (
        actor.account_type != AccountType.INTERNAL.value
        or actor.status != AccountStatus.ACTIVE.value
    ):
        return

    instance = _get_ticket_sla_instance(session, ticket_id=ticket.id)
    if instance is None or instance.first_response_met_at is not None:
        return

    now = ensure_utc(clock())
    instance.first_response_met_at = now
    if now > ensure_utc(instance.first_response_deadline_at):
        instance.first_response_status = SlaClockStatus.BREACHED.value
        if instance.first_response_breached_at is None:
            instance.first_response_breached_at = ensure_utc(
                instance.first_response_deadline_at
            )
    else:
        instance.first_response_status = SlaClockStatus.MET.value
    instance.last_calculated_at = now

    _record_sla_event(
        session,
        instance=instance,
        event_type=SlaEventType.FIRST_RESPONSE_MET,
        summary=f"First response recorded by {actor.display_name}.",
        actor_user_id=actor.id,
        metadata={"status": instance.first_response_status},
        now=now,
    )


def handle_ticket_status_change(
    session: Session,
    *,
    ticket: Ticket,
    old_status: str,
    new_status: str,
    actor_user_id: uuid.UUID | None,
    clock: ClockFn = utc_now,
) -> None:
    """Pause/resume SLA clocks on waiting_on_customer and mark resolution on terminal state."""
    instance = _get_ticket_sla_instance(session, ticket_id=ticket.id)
    if instance is None:
        return

    now = ensure_utc(clock())
    snapshot = instance.policy_snapshot_json or {}
    pause_enabled = bool(snapshot.get("pause_on_waiting_on_customer", True))
    use_biz = bool(snapshot.get("use_business_hours", False))
    cal_spec = calendar_from_snapshot(snapshot)

    # 1. Resume if currently paused and leaving waiting_on_customer
    if instance.is_paused and new_status != TicketStatus.WAITING_ON_CUSTOMER.value:
        paused_at = ensure_utc(instance.paused_at) if instance.paused_at else now
        if now > paused_at:
            if use_biz and cal_spec is not None:
                delta_seconds = business_seconds_between(paused_at, now, cal_spec)
            else:
                delta_seconds = int((now - paused_at).total_seconds())
        else:
            delta_seconds = 0

        if delta_seconds > 0:
            instance.accumulated_paused_seconds += delta_seconds
            if instance.first_response_met_at is None:
                if use_biz and cal_spec is not None:
                    instance.first_response_deadline_at = advance_business_seconds(
                        instance.first_response_deadline_at, delta_seconds, cal_spec
                    )
                else:
                    instance.first_response_deadline_at = (
                        ensure_utc(instance.first_response_deadline_at)
                        + timedelta(seconds=delta_seconds)
                    )
            if instance.resolution_met_at is None:
                if use_biz and cal_spec is not None:
                    instance.resolution_deadline_at = advance_business_seconds(
                        instance.resolution_deadline_at, delta_seconds, cal_spec
                    )
                else:
                    instance.resolution_deadline_at = (
                        ensure_utc(instance.resolution_deadline_at)
                        + timedelta(seconds=delta_seconds)
                    )

        instance.is_paused = False
        instance.paused_at = None
        if instance.first_response_status == SlaClockStatus.PAUSED.value:
            instance.first_response_status = SlaClockStatus.ACTIVE.value
        if instance.resolution_status == SlaClockStatus.PAUSED.value:
            instance.resolution_status = SlaClockStatus.ACTIVE.value
        instance.last_calculated_at = now
        _record_sla_event(
            session,
            instance=instance,
            event_type=SlaEventType.SLA_RESUMED,
            summary=f"SLA clock resumed after {delta_seconds}s paused.",
            actor_user_id=actor_user_id,
            metadata={"paused_delta_seconds": delta_seconds},
            now=now,
        )

    # 2. Pause if entering waiting_on_customer and policy permits
    if (
        new_status == TicketStatus.WAITING_ON_CUSTOMER.value
        and pause_enabled
        and not instance.is_paused
        and instance.resolution_met_at is None
    ):
        instance.is_paused = True
        instance.paused_at = now
        if instance.first_response_status == SlaClockStatus.ACTIVE.value:
            instance.first_response_status = SlaClockStatus.PAUSED.value
        if instance.resolution_status == SlaClockStatus.ACTIVE.value:
            instance.resolution_status = SlaClockStatus.PAUSED.value
        instance.last_calculated_at = now
        _record_sla_event(
            session,
            instance=instance,
            event_type=SlaEventType.SLA_PAUSED,
            summary="SLA clock paused while waiting on customer.",
            actor_user_id=actor_user_id,
            metadata={"from_status": old_status, "to_status": new_status},
            now=now,
        )

    # 3. Resolution completion
    if new_status in _QUALIFYING_RESOLUTION_STATUSES and instance.resolution_met_at is None:
        instance.resolution_met_at = now
        if now > ensure_utc(instance.resolution_deadline_at):
            instance.resolution_status = SlaClockStatus.BREACHED.value
            if instance.resolution_breached_at is None:
                instance.resolution_breached_at = ensure_utc(instance.resolution_deadline_at)
        else:
            instance.resolution_status = SlaClockStatus.MET.value
        instance.last_calculated_at = now
        _record_sla_event(
            session,
            instance=instance,
            event_type=SlaEventType.RESOLUTION_MET,
            summary=f"Ticket reached terminal status '{new_status}'.",
            actor_user_id=actor_user_id,
            metadata={"status": instance.resolution_status},
            now=now,
        )


def handle_ticket_priority_change(
    session: Session,
    *,
    ticket: Ticket,
    old_priority: str,
    new_priority: str,
    actor_user_id: uuid.UUID | None,
    clock: ClockFn = utc_now,
) -> TicketSlaInstance | None:
    """Re-evaluate matching SLA policy and recalculate deadlines on priority change."""
    if old_priority == new_priority:
        return _get_ticket_sla_instance(session, ticket_id=ticket.id)
    return recalculate_ticket_sla(
        session,
        ticket=ticket,
        actor_user_id=actor_user_id,
        reason=f"Priority changed from '{old_priority}' to '{new_priority}'.",
        clock=clock,
    )


def recalculate_ticket_sla(
    session: Session,
    *,
    ticket: Ticket,
    actor_user_id: uuid.UUID | None,
    reason: str,
    clock: ClockFn = utc_now,
) -> TicketSlaInstance | None:
    """Safely recalculate deadlines preserving historical met timestamps & paused seconds."""
    now = ensure_utc(clock())
    instance = _get_ticket_sla_instance(session, ticket_id=ticket.id)
    matching = find_matching_sla_policy(
        session,
        organization_id=ticket.organization_id,
        priority=ticket.priority,
        category=ticket.category,
        now=now,
    )

    if instance is None:
        if matching is None:
            return None
        return apply_sla_to_ticket(
            session, ticket=ticket, actor_user_id=actor_user_id, clock=lambda: now
        )

    snapshot = (
        _policy_to_snapshot(matching)
        if matching is not None
        else instance.policy_snapshot_json
    )
    policy_changed = (
        matching is not None
        and (
            instance.sla_policy_id != matching.id
            or instance.policy_version != matching.version
        )
    )

    if matching is not None:
        instance.sla_policy_id = matching.id
        instance.policy_name = matching.name
        instance.policy_version = matching.version
        instance.policy_snapshot_json = snapshot

    cal_spec = calendar_from_snapshot(snapshot)
    use_biz = bool(snapshot.get("use_business_hours", False))
    first_resp_minutes = int(snapshot["first_response_target_minutes"])
    resolution_minutes = int(snapshot["resolution_target_minutes"])
    start_ts = ensure_utc(ticket.created_at) if ticket.created_at else now

    if instance.first_response_met_at is None:
        instance.first_response_deadline_at = calculate_sla_deadline(
            start_utc=start_ts,
            target_minutes=first_resp_minutes,
            use_business_hours=use_biz,
            calendar=cal_spec,
            paused_seconds=instance.accumulated_paused_seconds,
        )
    if instance.resolution_met_at is None:
        instance.resolution_deadline_at = calculate_sla_deadline(
            start_utc=start_ts,
            target_minutes=resolution_minutes,
            use_business_hours=use_biz,
            calendar=cal_spec,
            paused_seconds=instance.accumulated_paused_seconds,
        )
    instance.last_calculated_at = now

    if policy_changed and matching is not None:
        _record_sla_event(
            session,
            instance=instance,
            event_type=SlaEventType.POLICY_CHANGED,
            summary=f"SLA policy updated to '{matching.name}' (v{matching.version}).",
            actor_user_id=actor_user_id,
            metadata={"reason": reason, "policy_version": matching.version},
            now=now,
        )
    _record_sla_event(
        session,
        instance=instance,
        event_type=SlaEventType.DEADLINE_RECALCULATED,
        summary=reason,
        actor_user_id=actor_user_id,
        metadata={
            "first_response_deadline_at": instance.first_response_deadline_at.isoformat(),
            "resolution_deadline_at": instance.resolution_deadline_at.isoformat(),
        },
        now=now,
    )
    return instance


def _resolve_escalation_target_user(
    session: Session,
    *,
    ticket: Ticket,
    target_type: str,
) -> uuid.UUID | None:
    if target_type == EscalationTargetType.ASSIGNED_PSE.value:
        return ticket.assigned_engineer_user_id

    if target_type in {
        EscalationTargetType.SUPPORT_MANAGER.value,
        EscalationTargetType.ORG_SUPPORT_LEAD.value,
    }:
        # Find an active support manager with an active grant or global support_manager role
        stmt = (
            select(User.id)
            .join(UserGlobalRole, UserGlobalRole.user_id == User.id)
            .join(Role, Role.id == UserGlobalRole.role_id)
            .where(
                Role.key == RoleKey.SUPPORT_MANAGER.value,
                User.account_type == AccountType.INTERNAL.value,
                User.status == AccountStatus.ACTIVE.value,
            )
            .limit(1)
        )
        return session.scalar(stmt)
    return None


def evaluate_sla_and_escalations_batch(
    session: Session,
    *,
    batch_size: int = 100,
    clock: ClockFn = utc_now,
    organization_id: uuid.UUID | None = None,
) -> dict[str, int]:
    """Scan active SLA instances, record breaches, and trigger idempotent escalations."""
    now = ensure_utc(clock())
    stmt = (
        select(TicketSlaInstance)
        .options(joinedload(TicketSlaInstance.ticket))
        .where(
            TicketSlaInstance.is_paused.is_(False),
            (
                TicketSlaInstance.first_response_status.in_(
                    [SlaClockStatus.ACTIVE.value, SlaClockStatus.BREACHED.value]
                )
                | TicketSlaInstance.resolution_status.in_(
                    [SlaClockStatus.ACTIVE.value, SlaClockStatus.BREACHED.value]
                )
            ),
        )
        .order_by(TicketSlaInstance.resolution_deadline_at.asc())
        .limit(batch_size)
    )
    if organization_id is not None:
        stmt = stmt.where(TicketSlaInstance.organization_id == organization_id)

    # PostgreSQL concurrent safety: skip rows locked by another worker
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True, of=TicketSlaInstance)

    instances = list(session.scalars(stmt).all())
    breaches_recorded = 0
    escalations_triggered = 0
    settings = get_settings()
    warning_delta = timedelta(minutes=settings.notification_sla_warning_minutes)

    for instance in instances:
        # 1. Approaching breach & breach checks
        fr_deadline = ensure_utc(instance.first_response_deadline_at)
        if (
            instance.first_response_met_at is None
            and instance.first_response_status == SlaClockStatus.ACTIVE.value
            and fr_deadline - warning_delta <= now < fr_deadline
            and instance.ticket is not None
        ):
            emit_sla_event_notification(
                session,
                ticket=instance.ticket,
                event_type=NotificationEventType.INTERNAL_SLA_APPROACHING_BREACH,
                dedup_key=f"sla:{instance.id}:first_response_warning",
                settings=settings,
            )

        if (
            instance.first_response_met_at is None
            and instance.first_response_status == SlaClockStatus.ACTIVE.value
            and now >= fr_deadline
        ):
            instance.first_response_status = SlaClockStatus.BREACHED.value
            instance.first_response_breached_at = now
            breaches_recorded += 1
            _record_sla_event(
                session,
                instance=instance,
                event_type=SlaEventType.RESPONSE_BREACHED,
                summary="First-response SLA deadline breached.",
                metadata={
                    "deadline_at": fr_deadline.isoformat()
                },
                now=now,
            )
            if instance.ticket is not None:
                emit_sla_event_notification(
                    session,
                    ticket=instance.ticket,
                    event_type=NotificationEventType.INTERNAL_SLA_BREACHED,
                    dedup_key=f"sla:{instance.id}:first_response_breached",
                    settings=settings,
                )

        res_deadline = ensure_utc(instance.resolution_deadline_at)
        if (
            instance.resolution_met_at is None
            and instance.resolution_status == SlaClockStatus.ACTIVE.value
            and res_deadline - warning_delta <= now < res_deadline
            and instance.ticket is not None
        ):
            emit_sla_event_notification(
                session,
                ticket=instance.ticket,
                event_type=NotificationEventType.INTERNAL_SLA_APPROACHING_BREACH,
                dedup_key=f"sla:{instance.id}:resolution_warning",
                settings=settings,
            )

        if (
            instance.resolution_met_at is None
            and instance.resolution_status == SlaClockStatus.ACTIVE.value
            and now >= res_deadline
        ):
            instance.resolution_status = SlaClockStatus.BREACHED.value
            instance.resolution_breached_at = now
            breaches_recorded += 1
            _record_sla_event(
                session,
                instance=instance,
                event_type=SlaEventType.RESOLUTION_BREACHED,
                summary="Resolution SLA deadline breached.",
                metadata={
                    "deadline_at": res_deadline.isoformat()
                },
                now=now,
            )
            if instance.ticket is not None:
                emit_sla_event_notification(
                    session,
                    ticket=instance.ticket,
                    event_type=NotificationEventType.INTERNAL_SLA_BREACHED,
                    dedup_key=f"sla:{instance.id}:resolution_breached",
                    settings=settings,
                )

        instance.last_calculated_at = now

        # 2. Escalation level evaluation
        esc_policy_id_raw = (instance.policy_snapshot_json or {}).get("escalation_policy_id")
        if not esc_policy_id_raw:
            continue
        esc_policy_id = uuid.UUID(str(esc_policy_id_raw))
        levels = list(
            session.scalars(
                select(EscalationLevel)
                .where(
                    EscalationLevel.escalation_policy_id == esc_policy_id,
                    EscalationLevel.is_active.is_(True),
                )
                .order_by(EscalationLevel.level_order.asc())
            ).all()
        )
        for level in levels:
            if level.sla_metric == SlaMetric.FIRST_RESPONSE.value:
                if instance.first_response_met_at is not None:
                    continue
                deadline = ensure_utc(instance.first_response_deadline_at)
            else:
                if instance.resolution_met_at is not None:
                    continue
                deadline = ensure_utc(instance.resolution_deadline_at)

            trigger_at = deadline + timedelta(minutes=level.trigger_offset_minutes)
            if now < trigger_at:
                continue

            existing = session.scalar(
                select(TicketEscalation).where(
                    TicketEscalation.ticket_sla_instance_id == instance.id,
                    TicketEscalation.escalation_level_id == level.id,
                )
            )
            if existing is not None:
                continue

            target_user_id = _resolve_escalation_target_user(
                session, ticket=instance.ticket, target_type=level.target_type
            )
            try:
                with session.begin_nested():
                    escalation = TicketEscalation(
                        organization_id=instance.organization_id,
                        ticket_id=instance.ticket_id,
                        ticket_sla_instance_id=instance.id,
                        escalation_level_id=level.id,
                        level_order=level.level_order,
                        sla_metric=level.sla_metric,
                        target_type=level.target_type,
                        target_user_id=target_user_id,
                        status=EscalationStatus.OPEN.value,
                        triggered_at=now,
                    )
                    session.add(escalation)
                    session.flush()
            except IntegrityError:
                # Concurrent worker inserted first; idempotently ignore
                continue

            escalations_triggered += 1
            _record_sla_event(
                session,
                instance=instance,
                event_type=SlaEventType.ESCALATION_TRIGGERED,
                summary=(
                    f"Escalation level {level.level_order} triggered for {level.sla_metric}."
                ),
                metadata={
                    "level_order": level.level_order,
                    "sla_metric": level.sla_metric,
                    "target_type": level.target_type,
                    "correlation_id": get_correlation_id(),
                },
                now=now,
            )
            if instance.ticket is not None:
                emit_escalation_notification(
                    session,
                    escalation=escalation,
                    ticket=instance.ticket,
                    event_type=NotificationEventType.INTERNAL_ESCALATION_CREATED,
                    status_label="created",
                    settings=settings,
                )

    session.commit()
    return {
        "evaluated": len(instances),
        "breaches_recorded": breaches_recorded,
        "escalations_triggered": escalations_triggered,
    }
