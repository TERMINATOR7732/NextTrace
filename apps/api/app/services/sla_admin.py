"""Service layer for SLA policies, business calendars, escalations, and summaries."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.authorization.service import resolve_global_authorization
from app.core.domain_errors import DomainValidationError, NotFoundError, RoleScopeViolationError
from app.models.enums import (
    AccountStatus,
    AccountType,
    EscalationStatus,
    EscalationTargetType,
    NotificationEventType,
    SlaClockStatus,
    SlaEventType,
    SlaMetric,
)
from app.models.mixins import utc_now
from app.models.sla import (
    BusinessCalendar,
    EscalationLevel,
    EscalationPolicy,
    SlaPolicy,
    TicketEscalation,
    TicketSlaEvent,
    TicketSlaInstance,
)
from app.models.user import User
from app.schemas.sla import (
    BusinessCalendarCreateRequest,
    BusinessCalendarRead,
    BusinessCalendarUpdateRequest,
    EscalationLevelRead,
    EscalationPolicyCreateRequest,
    EscalationPolicyRead,
    OrganizationSlaSummaryRead,
    SlaPolicyCreateRequest,
    SlaPolicyRead,
    SlaPolicyUpdateRequest,
    TicketEscalationRead,
    TicketSlaEventRead,
    TicketSlaRead,
)
from app.services.internal_ticket import list_authorized_support_organization_ids
from app.services.notification import emit_escalation_notification
from app.services.sla_calculator import (
    CalendarValidationError,
    ensure_utc,
    parse_business_calendar_spec,
)
from app.services.sla_engine import recalculate_ticket_sla
from app.tenancy.context import set_postgres_tenant_context
from app.tenancy.models import TenantContext
from app.tenancy.service import resolve_tenant_context


def _to_calendar_read(cal: BusinessCalendar) -> BusinessCalendarRead:
    return BusinessCalendarRead(
        id=cal.id,
        organization_id=cal.organization_id,
        name=cal.name,
        timezone=cal.timezone,
        working_days=list(cal.working_days_json),
        working_intervals=list(cal.working_intervals_json),
        holidays=list(cal.holidays_json),
        exceptional_working_days=dict(cal.exceptional_working_days_json),
        is_active=cal.is_active,
        created_at=cal.created_at,
        updated_at=cal.updated_at,
    )


def _to_escalation_policy_read(pol: EscalationPolicy) -> EscalationPolicyRead:
    return EscalationPolicyRead(
        id=pol.id,
        organization_id=pol.organization_id,
        name=pol.name,
        description=pol.description,
        is_active=pol.is_active,
        levels=[
            EscalationLevelRead(
                id=lvl.id,
                level_order=lvl.level_order,
                sla_metric=SlaMetric(lvl.sla_metric),
                trigger_offset_minutes=lvl.trigger_offset_minutes,
                target_type=EscalationTargetType(lvl.target_type),
                target_role_key=lvl.target_role_key,
                require_acknowledgement=lvl.require_acknowledgement,
                is_active=lvl.is_active,
            )
            for lvl in pol.levels
        ],
        created_at=pol.created_at,
        updated_at=pol.updated_at,
    )


def _to_sla_policy_read(pol: SlaPolicy) -> SlaPolicyRead:
    return SlaPolicyRead(
        id=pol.id,
        organization_id=pol.organization_id,
        name=pol.name,
        description=pol.description,
        version=pol.version,
        is_active=pol.is_active,
        effective_from=pol.effective_from,
        effective_until=pol.effective_until,
        priorities=list(pol.priorities_json),
        categories=list(pol.categories_json) if pol.categories_json is not None else None,
        first_response_target_minutes=pol.first_response_target_minutes,
        resolution_target_minutes=pol.resolution_target_minutes,
        use_business_hours=pol.use_business_hours,
        business_calendar_id=pol.business_calendar_id,
        pause_on_waiting_on_customer=pol.pause_on_waiting_on_customer,
        escalation_policy_id=pol.escalation_policy_id,
        created_at=pol.created_at,
        updated_at=pol.updated_at,
    )


def _to_ticket_sla_read(inst: TicketSlaInstance, *, now: datetime) -> TicketSlaRead:
    now_utc = ensure_utc(now)
    resp_rem: int | None = None
    if inst.first_response_met_at is None:
        resp_rem = int((ensure_utc(inst.first_response_deadline_at) - now_utc).total_seconds())
    res_rem: int | None = None
    if inst.resolution_met_at is None:
        res_rem = int((ensure_utc(inst.resolution_deadline_at) - now_utc).total_seconds())

    return TicketSlaRead(
        id=inst.id,
        organization_id=inst.organization_id,
        ticket_id=inst.ticket_id,
        sla_policy_id=inst.sla_policy_id,
        policy_name=inst.policy_name,
        policy_version=inst.policy_version,
        first_response_deadline_at=inst.first_response_deadline_at,
        resolution_deadline_at=inst.resolution_deadline_at,
        first_response_met_at=inst.first_response_met_at,
        resolution_met_at=inst.resolution_met_at,
        first_response_breached_at=inst.first_response_breached_at,
        resolution_breached_at=inst.resolution_breached_at,
        first_response_status=SlaClockStatus(inst.first_response_status),
        resolution_status=SlaClockStatus(inst.resolution_status),
        first_response_remaining_seconds=resp_rem,
        resolution_remaining_seconds=res_rem,
        is_paused=inst.is_paused,
        paused_at=inst.paused_at,
        accumulated_paused_seconds=inst.accumulated_paused_seconds,
        last_calculated_at=inst.last_calculated_at,
    )


def _to_escalation_read(esc: TicketEscalation) -> TicketEscalationRead:
    return TicketEscalationRead(
        id=esc.id,
        organization_id=esc.organization_id,
        ticket_id=esc.ticket_id,
        ticket_sla_instance_id=esc.ticket_sla_instance_id,
        level_order=esc.level_order,
        sla_metric=SlaMetric(esc.sla_metric),
        target_type=EscalationTargetType(esc.target_type),
        target_user_id=esc.target_user_id,
        target_display_name=esc.target_user.display_name if esc.target_user else None,
        status=EscalationStatus(esc.status),
        triggered_at=esc.triggered_at,
        acknowledged_at=esc.acknowledged_at,
        acknowledged_by_user_id=esc.acknowledged_by_user_id,
        acknowledged_by_display_name=(
            esc.acknowledged_by.display_name if esc.acknowledged_by else None
        ),
        resolved_at=esc.resolved_at,
        resolved_by_user_id=esc.resolved_by_user_id,
        notes=esc.notes,
    )


def list_business_calendars(
    session: Session, *, tenant_context: TenantContext
) -> list[BusinessCalendarRead]:
    stmt = (
        select(BusinessCalendar)
        .where(BusinessCalendar.organization_id == tenant_context.organization_id)
        .order_by(BusinessCalendar.created_at.desc())
    )
    return [_to_calendar_read(c) for c in session.scalars(stmt).all()]


def create_business_calendar(
    session: Session,
    *,
    tenant_context: TenantContext,
    payload: BusinessCalendarCreateRequest,
) -> BusinessCalendarRead:
    intervals = [{"start": iv.start, "end": iv.end} for iv in payload.working_intervals]
    exceptions = {
        day: [{"start": iv.start, "end": iv.end} for iv in ivs]
        for day, ivs in payload.exceptional_working_days.items()
    }
    try:
        parse_business_calendar_spec(
            timezone_name=payload.timezone,
            working_days=payload.working_days,
            working_intervals=intervals,
            holidays=payload.holidays,
            exceptional_working_days=exceptions,
        )
    except CalendarValidationError as exc:
        raise DomainValidationError(str(exc)) from exc

    cal = BusinessCalendar(
        organization_id=tenant_context.organization_id,
        name=payload.name.strip(),
        timezone=payload.timezone.strip(),
        working_days_json=sorted(set(payload.working_days)),
        working_intervals_json=intervals,
        holidays_json=list(payload.holidays),
        exceptional_working_days_json=exceptions,
        is_active=True,
    )
    session.add(cal)
    session.flush()
    session.refresh(cal)
    result = _to_calendar_read(cal)
    session.commit()
    return result


def update_business_calendar(
    session: Session,
    *,
    tenant_context: TenantContext,
    calendar_id: uuid.UUID,
    payload: BusinessCalendarUpdateRequest,
) -> BusinessCalendarRead:
    cal = session.scalar(
        select(BusinessCalendar).where(
            BusinessCalendar.id == calendar_id,
            BusinessCalendar.organization_id == tenant_context.organization_id,
        )
    )
    if cal is None:
        raise NotFoundError("Business calendar not found.")

    tz = payload.timezone.strip() if payload.timezone is not None else cal.timezone
    days = (
        sorted(set(payload.working_days))
        if payload.working_days is not None
        else list(cal.working_days_json)
    )
    intervals = (
        [{"start": iv.start, "end": iv.end} for iv in payload.working_intervals]
        if payload.working_intervals is not None
        else list(cal.working_intervals_json)
    )
    holidays = (
        list(payload.holidays) if payload.holidays is not None else list(cal.holidays_json)
    )
    exceptions = (
        {
            day: [{"start": iv.start, "end": iv.end} for iv in ivs]
            for day, ivs in payload.exceptional_working_days.items()
        }
        if payload.exceptional_working_days is not None
        else dict(cal.exceptional_working_days_json)
    )
    try:
        parse_business_calendar_spec(
            timezone_name=tz,
            working_days=days,
            working_intervals=intervals,
            holidays=holidays,
            exceptional_working_days=exceptions,
        )
    except CalendarValidationError as exc:
        raise DomainValidationError(str(exc)) from exc

    if payload.name is not None:
        cal.name = payload.name.strip()
    cal.timezone = tz
    cal.working_days_json = days
    cal.working_intervals_json = intervals
    cal.holidays_json = holidays
    cal.exceptional_working_days_json = exceptions
    if payload.is_active is not None:
        cal.is_active = payload.is_active

    session.flush()
    session.refresh(cal)
    result = _to_calendar_read(cal)
    session.commit()
    return result


def list_escalation_policies(
    session: Session, *, tenant_context: TenantContext
) -> list[EscalationPolicyRead]:
    stmt = (
        select(EscalationPolicy)
        .options(joinedload(EscalationPolicy.levels))
        .where(EscalationPolicy.organization_id == tenant_context.organization_id)
        .order_by(EscalationPolicy.created_at.desc())
    )
    return [_to_escalation_policy_read(p) for p in session.scalars(stmt).unique().all()]


def create_escalation_policy(
    session: Session,
    *,
    tenant_context: TenantContext,
    payload: EscalationPolicyCreateRequest,
) -> EscalationPolicyRead:
    seen_orders: set[int] = set()
    for lvl in payload.levels:
        if lvl.level_order in seen_orders:
            raise DomainValidationError(f"Duplicate escalation level_order: {lvl.level_order}")
        seen_orders.add(lvl.level_order)

    policy = EscalationPolicy(
        organization_id=tenant_context.organization_id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        is_active=True,
    )
    session.add(policy)
    session.flush()

    for lvl in payload.levels:
        session.add(
            EscalationLevel(
                organization_id=tenant_context.organization_id,
                escalation_policy_id=policy.id,
                level_order=lvl.level_order,
                sla_metric=lvl.sla_metric.value,
                trigger_offset_minutes=lvl.trigger_offset_minutes,
                target_type=lvl.target_type.value,
                target_role_key=lvl.target_role_key,
                require_acknowledgement=lvl.require_acknowledgement,
                is_active=lvl.is_active,
            )
        )

    session.commit()
    reloaded = session.scalar(
        select(EscalationPolicy)
        .options(joinedload(EscalationPolicy.levels))
        .where(EscalationPolicy.id == policy.id)
    )
    if reloaded is None:
        raise NotFoundError("Escalation policy not found after creation.")
    return _to_escalation_policy_read(reloaded)


def list_sla_policies(
    session: Session, *, tenant_context: TenantContext
) -> list[SlaPolicyRead]:
    stmt = (
        select(SlaPolicy)
        .where(SlaPolicy.organization_id == tenant_context.organization_id)
        .order_by(SlaPolicy.created_at.desc())
    )
    return [_to_sla_policy_read(p) for p in session.scalars(stmt).all()]


def _validate_policy_refs(
    session: Session,
    *,
    organization_id: uuid.UUID,
    use_business_hours: bool,
    business_calendar_id: uuid.UUID | None,
    escalation_policy_id: uuid.UUID | None,
) -> None:
    if use_business_hours and business_calendar_id is None:
        raise DomainValidationError(
            "business_calendar_id is required when use_business_hours is enabled."
        )
    if business_calendar_id is not None:
        cal = session.scalar(
            select(BusinessCalendar).where(
                BusinessCalendar.id == business_calendar_id,
                BusinessCalendar.organization_id == organization_id,
            )
        )
        if cal is None:
            raise DomainValidationError("Referenced business calendar not found in organization.")
    if escalation_policy_id is not None:
        esc = session.scalar(
            select(EscalationPolicy).where(
                EscalationPolicy.id == escalation_policy_id,
                EscalationPolicy.organization_id == organization_id,
            )
        )
        if esc is None:
            raise DomainValidationError("Referenced escalation policy not found in organization.")


def create_sla_policy(
    session: Session,
    *,
    tenant_context: TenantContext,
    payload: SlaPolicyCreateRequest,
) -> SlaPolicyRead:
    _validate_policy_refs(
        session,
        organization_id=tenant_context.organization_id,
        use_business_hours=payload.use_business_hours,
        business_calendar_id=payload.business_calendar_id,
        escalation_policy_id=payload.escalation_policy_id,
    )
    if payload.resolution_target_minutes < payload.first_response_target_minutes:
        raise DomainValidationError(
            "resolution_target_minutes must be >= first_response_target_minutes."
        )

    policy = SlaPolicy(
        organization_id=tenant_context.organization_id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        version=1,
        is_active=True,
        effective_from=payload.effective_from or utc_now(),
        effective_until=payload.effective_until,
        priorities_json=[p.value for p in payload.priorities],
        categories_json=(
            [c.value for c in payload.categories] if payload.categories is not None else None
        ),
        first_response_target_minutes=payload.first_response_target_minutes,
        resolution_target_minutes=payload.resolution_target_minutes,
        use_business_hours=payload.use_business_hours,
        business_calendar_id=payload.business_calendar_id,
        pause_on_waiting_on_customer=payload.pause_on_waiting_on_customer,
        escalation_policy_id=payload.escalation_policy_id,
    )
    session.add(policy)
    session.flush()
    session.refresh(policy)
    result = _to_sla_policy_read(policy)
    session.commit()
    return result


def update_sla_policy(
    session: Session,
    *,
    tenant_context: TenantContext,
    policy_id: uuid.UUID,
    payload: SlaPolicyUpdateRequest,
) -> SlaPolicyRead:
    policy = session.scalar(
        select(SlaPolicy).where(
            SlaPolicy.id == policy_id,
            SlaPolicy.organization_id == tenant_context.organization_id,
        )
    )
    if policy is None:
        raise NotFoundError("SLA policy not found.")

    use_biz = (
        payload.use_business_hours
        if payload.use_business_hours is not None
        else policy.use_business_hours
    )
    cal_id = (
        payload.business_calendar_id
        if payload.business_calendar_id is not None
        else policy.business_calendar_id
    )
    esc_id = (
        payload.escalation_policy_id
        if payload.escalation_policy_id is not None
        else policy.escalation_policy_id
    )
    _validate_policy_refs(
        session,
        organization_id=tenant_context.organization_id,
        use_business_hours=use_biz,
        business_calendar_id=cal_id,
        escalation_policy_id=esc_id,
    )

    first_resp = (
        payload.first_response_target_minutes
        if payload.first_response_target_minutes is not None
        else policy.first_response_target_minutes
    )
    res_min = (
        payload.resolution_target_minutes
        if payload.resolution_target_minutes is not None
        else policy.resolution_target_minutes
    )
    if res_min < first_resp:
        raise DomainValidationError(
            "resolution_target_minutes must be >= first_response_target_minutes."
        )

    if payload.name is not None:
        policy.name = payload.name.strip()
    if payload.description is not None:
        policy.description = payload.description.strip()
    if payload.is_active is not None:
        policy.is_active = payload.is_active
    if payload.priorities is not None:
        policy.priorities_json = [p.value for p in payload.priorities]
    if payload.categories is not None:
        policy.categories_json = [c.value for c in payload.categories]
    policy.first_response_target_minutes = first_resp
    policy.resolution_target_minutes = res_min
    policy.use_business_hours = use_biz
    policy.business_calendar_id = cal_id
    if payload.pause_on_waiting_on_customer is not None:
        policy.pause_on_waiting_on_customer = payload.pause_on_waiting_on_customer
    policy.escalation_policy_id = esc_id
    if payload.effective_until is not None:
        policy.effective_until = payload.effective_until
    policy.version += 1

    session.flush()
    session.refresh(policy)
    result = _to_sla_policy_read(policy)
    session.commit()
    return result


def get_ticket_sla_detail(
    session: Session,
    *,
    ticket_id: uuid.UUID,
    organization_id: uuid.UUID,
) -> TicketSlaRead:
    inst = session.scalar(
        select(TicketSlaInstance).where(
            TicketSlaInstance.ticket_id == ticket_id,
            TicketSlaInstance.organization_id == organization_id,
        )
    )
    if inst is None:
        raise NotFoundError("No SLA instance is attached to this ticket.")
    return _to_ticket_sla_read(inst, now=utc_now())


def list_ticket_sla_events(
    session: Session,
    *,
    ticket_id: uuid.UUID,
    organization_id: uuid.UUID,
) -> list[TicketSlaEventRead]:
    stmt = (
        select(TicketSlaEvent)
        .options(joinedload(TicketSlaEvent.actor))
        .where(
            TicketSlaEvent.ticket_id == ticket_id,
            TicketSlaEvent.organization_id == organization_id,
        )
        .order_by(TicketSlaEvent.created_at.desc())
    )
    events = list(session.scalars(stmt).all())
    return [
        TicketSlaEventRead(
            id=ev.id,
            ticket_id=ev.ticket_id,
            event_type=SlaEventType(ev.event_type),
            summary=ev.summary,
            actor_user_id=ev.actor_user_id,
            actor_display_name=ev.actor.display_name if ev.actor else None,
            metadata=dict(ev.metadata_json or {}),
            created_at=ev.created_at,
        )
        for ev in events
    ]


def trigger_ticket_sla_recalculation(
    session: Session,
    *,
    ticket: Any,
    actor_user_id: uuid.UUID,
) -> TicketSlaRead:
    inst = recalculate_ticket_sla(
        session,
        ticket=ticket,
        actor_user_id=actor_user_id,
        reason="Manual SLA recalculation requested by support staff.",
    )
    session.commit()
    if inst is None:
        raise NotFoundError("No matching active SLA policy found for this ticket.")
    return _to_ticket_sla_read(inst, now=utc_now())


def list_authorized_escalations(
    session: Session,
    *,
    actor: User,
    status_filter: EscalationStatus | None = None,
    ticket_id: uuid.UUID | None = None,
) -> list[TicketEscalationRead]:
    if (
        actor.account_type != AccountType.INTERNAL.value
        or actor.status != AccountStatus.ACTIVE.value
    ):
        raise RoleScopeViolationError("Active internal account required.")
    _, perms = resolve_global_authorization(session, user=actor)
    if "support.sla.read" not in perms:
        raise RoleScopeViolationError("Missing support.sla.read permission.")

    authorized_orgs = list_authorized_support_organization_ids(session, user=actor)
    if not authorized_orgs:
        return []

    results: list[TicketEscalationRead] = []
    for org_id in authorized_orgs:
        set_postgres_tenant_context(session, organization_id=org_id, actor_user_id=actor.id)
        tenant_ctx = resolve_tenant_context(session, user=actor, organization_id=org_id)
        if tenant_ctx is None:
            continue
        stmt = (
            select(TicketEscalation)
            .options(
                joinedload(TicketEscalation.target_user),
                joinedload(TicketEscalation.acknowledged_by),
            )
            .where(TicketEscalation.organization_id == org_id)
            .order_by(TicketEscalation.triggered_at.desc())
        )
        if status_filter is not None:
            stmt = stmt.where(TicketEscalation.status == status_filter.value)
        if ticket_id is not None:
            stmt = stmt.where(TicketEscalation.ticket_id == ticket_id)
        results.extend(_to_escalation_read(e) for e in session.scalars(stmt).all())
    return results


def _resolve_escalation_in_scope(
    session: Session,
    *,
    actor: User,
    escalation_id: uuid.UUID,
) -> tuple[TicketEscalation, TicketSlaInstance]:
    if (
        actor.account_type != AccountType.INTERNAL.value
        or actor.status != AccountStatus.ACTIVE.value
    ):
        raise RoleScopeViolationError("Active internal account required.")
    _, perms = resolve_global_authorization(session, user=actor)
    if "support.sla.manage" not in perms:
        raise RoleScopeViolationError("Missing support.sla.manage permission.")

    authorized_orgs = list_authorized_support_organization_ids(session, user=actor)
    for org_id in authorized_orgs:
        set_postgres_tenant_context(session, organization_id=org_id, actor_user_id=actor.id)
        tenant_ctx = resolve_tenant_context(session, user=actor, organization_id=org_id)
        if tenant_ctx is None:
            continue
        esc = session.scalar(
            select(TicketEscalation)
            .options(
                joinedload(TicketEscalation.target_user),
                joinedload(TicketEscalation.acknowledged_by),
            )
            .where(
                TicketEscalation.id == escalation_id,
                TicketEscalation.organization_id == org_id,
            )
        )
        if esc is not None:
            inst = session.scalar(
                select(TicketSlaInstance).where(
                    TicketSlaInstance.id == esc.ticket_sla_instance_id
                )
            )
            if inst is None:
                raise NotFoundError("Ticket SLA instance not found for escalation.")
            return esc, inst

    raise NotFoundError("Escalation not found within your authorized support scope.")


def acknowledge_escalation(
    session: Session,
    *,
    actor: User,
    escalation_id: uuid.UUID,
    notes: str | None = None,
) -> TicketEscalationRead:
    esc, inst = _resolve_escalation_in_scope(
        session, actor=actor, escalation_id=escalation_id
    )
    if esc.status == EscalationStatus.RESOLVED.value:
        raise DomainValidationError("Cannot acknowledge an already resolved escalation.")
    now = utc_now()
    if esc.status == EscalationStatus.OPEN.value:
        esc.status = EscalationStatus.ACKNOWLEDGED.value
        esc.acknowledged_at = now
        esc.acknowledged_by_user_id = actor.id
        if notes:
            esc.notes = notes.strip()
        session.add(
            TicketSlaEvent(
                organization_id=esc.organization_id,
                ticket_id=esc.ticket_id,
                ticket_sla_instance_id=inst.id,
                actor_user_id=actor.id,
                event_type=SlaEventType.ESCALATION_ACKNOWLEDGED.value,
                summary=f"Escalation level {esc.level_order} acknowledged by {actor.display_name}.",
                metadata_json={"escalation_id": str(esc.id)},
                created_at=now,
            )
        )
        if inst.ticket is not None:
            emit_escalation_notification(
                session,
                escalation=esc,
                ticket=inst.ticket,
                event_type=NotificationEventType.INTERNAL_ESCALATION_UPDATED,
                status_label="resolved",
            )
        session.flush()
        session.refresh(esc)
        result = _to_escalation_read(esc)
        session.commit()
        return result
    return _to_escalation_read(esc)


def resolve_escalation(
    session: Session,
    *,
    actor: User,
    escalation_id: uuid.UUID,
    notes: str | None = None,
) -> TicketEscalationRead:
    esc, inst = _resolve_escalation_in_scope(
        session, actor=actor, escalation_id=escalation_id
    )
    now = utc_now()
    if esc.status != EscalationStatus.RESOLVED.value:
        esc.status = EscalationStatus.RESOLVED.value
        esc.resolved_at = now
        esc.resolved_by_user_id = actor.id
        if notes:
            esc.notes = notes.strip()
        session.add(
            TicketSlaEvent(
                organization_id=esc.organization_id,
                ticket_id=esc.ticket_id,
                ticket_sla_instance_id=inst.id,
                actor_user_id=actor.id,
                event_type=SlaEventType.ESCALATION_RESOLVED.value,
                summary=f"Escalation level {esc.level_order} resolved by {actor.display_name}.",
                metadata_json={"escalation_id": str(esc.id)},
                created_at=now,
            )
        )
        if inst.ticket is not None:
            emit_escalation_notification(
                session,
                escalation=esc,
                ticket=inst.ticket,
                event_type=NotificationEventType.INTERNAL_ESCALATION_UPDATED,
                status_label="resolved",
            )
        session.flush()
        session.refresh(esc)
        result = _to_escalation_read(esc)
        session.commit()
        return result
    return _to_escalation_read(esc)


def get_organization_sla_summary(
    session: Session, *, tenant_context: TenantContext
) -> OrganizationSlaSummaryRead:
    org_id = tenant_context.organization_id
    instances = list(
        session.scalars(
            select(TicketSlaInstance).where(TicketSlaInstance.organization_id == org_id)
        ).all()
    )
    open_escs = list(
        session.scalars(
            select(TicketEscalation).where(
                TicketEscalation.organization_id == org_id,
                TicketEscalation.status.in_(
                    [EscalationStatus.OPEN.value, EscalationStatus.ACKNOWLEDGED.value]
                ),
            )
        ).all()
    )
    return OrganizationSlaSummaryRead(
        organization_id=org_id,
        total_tracked=len(instances),
        active_count=sum(
            1
            for i in instances
            if not i.is_paused
            and (
                i.first_response_status == SlaClockStatus.ACTIVE.value
                or i.resolution_status == SlaClockStatus.ACTIVE.value
            )
        ),
        paused_count=sum(1 for i in instances if i.is_paused),
        response_met_count=sum(
            1 for i in instances if i.first_response_status == SlaClockStatus.MET.value
        ),
        response_breached_count=sum(
            1 for i in instances if i.first_response_status == SlaClockStatus.BREACHED.value
        ),
        resolution_met_count=sum(
            1 for i in instances if i.resolution_status == SlaClockStatus.MET.value
        ),
        resolution_breached_count=sum(
            1 for i in instances if i.resolution_status == SlaClockStatus.BREACHED.value
        ),
        open_escalations_count=len(open_escs),
    )
