"""Services for M09 Incident, Problem, and Post-Incident Review management."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import false, func, select
from sqlalchemy.orm import Session, selectinload

from app.models.enums import (
    IncidentEventType,
    IncidentSeverity,
    IncidentStatus,
    NotificationEventType,
    PostIncidentReviewStatus,
    ProblemEventType,
    ProblemStatus,
    SlaClockStatus,
    TicketMessageVisibility,
)
from app.models.incident import (
    Incident,
    IncidentCustomerUpdate,
    IncidentEvidenceLink,
    IncidentOrganization,
    IncidentTicketLink,
    IncidentTimelineEvent,
    PostIncidentActionItem,
    PostIncidentReview,
    Problem,
    ProblemEvidenceLink,
    ProblemIncidentLink,
    ProblemTicketLink,
    ProblemTimelineEvent,
)
from app.models.organization import Organization
from app.models.sla import TicketEscalation, TicketSlaInstance
from app.models.ticket import InvestigationEvidence, Ticket
from app.models.user import User
from app.schemas.incident import (
    IncidentAssignRequest,
    IncidentCreateRequest,
    IncidentCustomerUpdatePublishRequest,
    IncidentCustomerUpdateResponse,
    IncidentDetailResponse,
    IncidentEvidenceLinkResponse,
    IncidentLinkedTicketResponse,
    IncidentNoteCreateRequest,
    IncidentOrganizationResponse,
    IncidentSeverityChangeRequest,
    IncidentSummaryResponse,
    IncidentTimelineEventResponse,
    IncidentTransitionRequest,
    IncidentUpdateRequest,
    PostIncidentActionCreateRequest,
    PostIncidentActionResponse,
    PostIncidentActionUpdateRequest,
    PostIncidentReviewDecisionRequest,
    PostIncidentReviewResponse,
    PostIncidentReviewUpsertRequest,
    ProblemCreateRequest,
    ProblemDetailResponse,
    ProblemLinkedIncidentResponse,
    ProblemSummaryResponse,
    ProblemTimelineEventResponse,
    ProblemTransitionRequest,
    ProblemUpdateRequest,
)
from app.services.internal_ticket import (
    list_authorized_support_organization_ids,
    resolve_ticket_in_authorized_scope,
)
from app.services.notification import (
    emit_incident_customer_update,
    emit_incident_internal_event,
)
from app.tenancy.models import TenantContext


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _generate_reference(prefix: str) -> str:
    date_part = _utc_now().strftime("%Y%m%d")
    return f"{prefix}-{date_part}-{secrets.token_hex(3).upper()}"


_INCIDENT_TRANSITIONS: dict[IncidentStatus, set[IncidentStatus]] = {
    IncidentStatus.DETECTED: {
        IncidentStatus.INVESTIGATING,
        IncidentStatus.IDENTIFIED,
        IncidentStatus.MITIGATING,
        IncidentStatus.RESOLVED,
    },
    IncidentStatus.INVESTIGATING: {
        IncidentStatus.IDENTIFIED,
        IncidentStatus.MITIGATING,
        IncidentStatus.MONITORING,
        IncidentStatus.RESOLVED,
    },
    IncidentStatus.IDENTIFIED: {
        IncidentStatus.MITIGATING,
        IncidentStatus.MONITORING,
        IncidentStatus.RESOLVED,
    },
    IncidentStatus.MITIGATING: {
        IncidentStatus.MONITORING,
        IncidentStatus.RESOLVED,
    },
    IncidentStatus.MONITORING: {
        IncidentStatus.MITIGATING,
        IncidentStatus.RESOLVED,
    },
    IncidentStatus.RESOLVED: {
        IncidentStatus.CLOSED,
        IncidentStatus.INVESTIGATING,
    },
    IncidentStatus.CLOSED: {
        IncidentStatus.INVESTIGATING,
    },
}

_PROBLEM_TRANSITIONS: dict[ProblemStatus, set[ProblemStatus]] = {
    ProblemStatus.NEW: {
        ProblemStatus.INVESTIGATING,
        ProblemStatus.ROOT_CAUSE_IDENTIFIED,
        ProblemStatus.KNOWN_ERROR,
    },
    ProblemStatus.INVESTIGATING: {
        ProblemStatus.ROOT_CAUSE_IDENTIFIED,
        ProblemStatus.KNOWN_ERROR,
        ProblemStatus.FIX_IN_PROGRESS,
        ProblemStatus.RESOLVED,
    },
    ProblemStatus.ROOT_CAUSE_IDENTIFIED: {
        ProblemStatus.KNOWN_ERROR,
        ProblemStatus.FIX_IN_PROGRESS,
        ProblemStatus.RESOLVED,
    },
    ProblemStatus.KNOWN_ERROR: {
        ProblemStatus.FIX_IN_PROGRESS,
        ProblemStatus.RESOLVED,
    },
    ProblemStatus.FIX_IN_PROGRESS: {
        ProblemStatus.RESOLVED,
        ProblemStatus.KNOWN_ERROR,
    },
    ProblemStatus.RESOLVED: {
        ProblemStatus.CLOSED,
        ProblemStatus.INVESTIGATING,
    },
    ProblemStatus.CLOSED: {
        ProblemStatus.INVESTIGATING,
    },
}


def _validate_internal_assignee(db: Session, user_id: uuid.UUID | None) -> User | None:
    if user_id is None:
        return None
    target = db.scalar(select(User).where(User.id == user_id))
    if target is None or target.account_type != "internal":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assignee must be an active internal user.",
        )
    return target


def _compute_ticket_sla_status(sla: TicketSlaInstance | None) -> str | None:
    if sla is None:
        return None
    statuses = {sla.first_response_status, sla.resolution_status}
    if SlaClockStatus.BREACHED.value in statuses:
        return SlaClockStatus.BREACHED.value
    if SlaClockStatus.ACTIVE.value in statuses:
        return SlaClockStatus.ACTIVE.value
    if SlaClockStatus.PAUSED.value in statuses:
        return SlaClockStatus.PAUSED.value
    return SlaClockStatus.MET.value


def _build_linked_ticket_responses(
    db: Session,
    *,
    links: list[tuple[uuid.UUID, Ticket, datetime, datetime | None, str | None]],
) -> list[IncidentLinkedTicketResponse]:
    if not links:
        return []
    ticket_ids = [ticket.id for _, ticket, _, _, _ in links]
    org_ids = {ticket.organization_id for _, ticket, _, _, _ in links}
    orgs = {
        org.id: org
        for org in db.scalars(select(Organization).where(Organization.id.in_(org_ids))).all()
    }
    sla_by_ticket = {
        sla.ticket_id: sla
        for sla in db.scalars(
            select(TicketSlaInstance).where(TicketSlaInstance.ticket_id.in_(ticket_ids))
        ).all()
    }
    esc_counts = {
        row[0]: int(row[1])
        for row in db.execute(
            select(TicketEscalation.ticket_id, func.count(TicketEscalation.id))
            .where(TicketEscalation.ticket_id.in_(ticket_ids))
            .group_by(TicketEscalation.ticket_id)
        ).all()
    }
    results: list[IncidentLinkedTicketResponse] = []
    for link_id, ticket, linked_at, unlinked_at, unlink_reason in links:
        sla = sla_by_ticket.get(ticket.id)
        org = orgs.get(ticket.organization_id)
        results.append(
            IncidentLinkedTicketResponse(
                link_id=link_id,
                ticket_id=ticket.id,
                organization_id=ticket.organization_id,
                organization_name=org.name if org else str(ticket.organization_id),
                reference=ticket.reference,
                title=ticket.title,
                status=ticket.status,
                priority=ticket.priority,
                impact=ticket.impact,
                sla_status=_compute_ticket_sla_status(sla),
                first_response_due_at=sla.first_response_deadline_at if sla else None,
                resolution_due_at=sla.resolution_deadline_at if sla else None,
                escalation_count=esc_counts.get(ticket.id, 0),
                linked_at=linked_at,
                unlinked_at=unlinked_at,
                unlink_reason=unlink_reason,
            )
        )
    return results


def _record_incident_event(
    db: Session,
    *,
    incident_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    event_type: IncidentEventType,
    summary: str,
    visibility: TicketMessageVisibility = TicketMessageVisibility.INTERNAL_NOTE,
    body: str | None = None,
    metadata: dict[str, object] | None = None,
) -> IncidentTimelineEvent:
    event = IncidentTimelineEvent(
        incident_id=incident_id,
        actor_user_id=actor_user_id,
        event_type=event_type.value,
        visibility=visibility.value,
        summary=summary[:255],
        body=body,
        metadata_json=metadata or {},
    )
    db.add(event)
    return event


def _record_problem_event(
    db: Session,
    *,
    problem_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    event_type: ProblemEventType,
    summary: str,
    metadata: dict[str, object] | None = None,
) -> ProblemTimelineEvent:
    event = ProblemTimelineEvent(
        problem_id=problem_id,
        actor_user_id=actor_user_id,
        event_type=event_type.value,
        summary=summary[:255],
        metadata_json=metadata or {},
    )
    db.add(event)
    return event


def _get_authorized_incident(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
) -> tuple[Incident, set[uuid.UUID]]:
    incident = db.scalar(
        select(Incident)
        .options(selectinload(Incident.owner), selectinload(Incident.commander))
        .where(Incident.id == incident_id)
    )
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
    authorized_orgs = set(list_authorized_support_organization_ids(db, user=user))
    linked_orgs = list(
        db.scalars(
            select(IncidentOrganization.organization_id).where(
                IncidentOrganization.incident_id == incident.id
            )
        ).all()
    )
    if linked_orgs and not any(org_id in authorized_orgs for org_id in linked_orgs):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
    return incident, authorized_orgs


def _serialize_pir(review: PostIncidentReview | None) -> PostIncidentReviewResponse | None:
    if review is None:
        return None
    return PostIncidentReviewResponse(
        id=review.id,
        incident_id=review.incident_id,
        status=review.status,
        summary=review.summary,
        customer_service_impact=review.customer_service_impact,
        timeline_summary=review.timeline_summary,
        detection_method=review.detection_method,
        root_cause=review.root_cause,
        contributing_factors=review.contributing_factors,
        what_went_well=review.what_went_well,
        what_went_poorly=review.what_went_poorly,
        author_user_id=review.author_user_id,
        reviewer_user_id=review.reviewer_user_id,
        submitted_at=review.submitted_at,
        reviewed_at=review.reviewed_at,
        review_notes=review.review_notes,
        published_at=review.published_at,
        published_by_user_id=review.published_by_user_id,
        actions=[
            PostIncidentActionResponse(
                id=action.id,
                review_id=action.review_id,
                title=action.title,
                description=action.description,
                owner_user_id=action.owner_user_id,
                owner_name=action.owner.display_name if action.owner else None,
                target_date=action.target_date,
                status=action.status,
                created_at=action.created_at,
                updated_at=action.updated_at,
            )
            for action in sorted(review.actions, key=lambda item: item.created_at)
        ],
        created_at=review.created_at,
        updated_at=review.updated_at,
    )


def build_incident_detail(
    db: Session,
    *,
    incident: Incident,
    authorized_orgs: set[uuid.UUID],
) -> IncidentDetailResponse:
    org_filter = (
        IncidentOrganization.organization_id.in_(authorized_orgs)
        if authorized_orgs
        else false()
    )
    org_links = db.scalars(
        select(IncidentOrganization)
        .options(selectinload(IncidentOrganization.organization))
        .where(
            IncidentOrganization.incident_id == incident.id,
            org_filter,
        )
        .order_by(IncidentOrganization.created_at.asc())
    ).all()

    ticket_org_filter = (
        IncidentTicketLink.organization_id.in_(authorized_orgs)
        if authorized_orgs
        else false()
    )
    ticket_link_rows = db.execute(
        select(IncidentTicketLink, Ticket)
        .join(Ticket, Ticket.id == IncidentTicketLink.ticket_id)
        .where(
            IncidentTicketLink.incident_id == incident.id,
            ticket_org_filter,
        )
        .order_by(IncidentTicketLink.created_at.asc())
    ).all()
    linked_tickets = _build_linked_ticket_responses(
        db,
        links=[
            (link.id, ticket, link.created_at, link.unlinked_at, link.unlink_reason)
            for link, ticket in ticket_link_rows
        ],
    )

    ev_org_filter = (
        IncidentEvidenceLink.organization_id.in_(authorized_orgs)
        if authorized_orgs
        else false()
    )
    evidence_rows = db.execute(
        select(IncidentEvidenceLink, InvestigationEvidence)
        .join(InvestigationEvidence, InvestigationEvidence.id == IncidentEvidenceLink.evidence_id)
        .where(
            IncidentEvidenceLink.incident_id == incident.id,
            ev_org_filter,
        )
        .order_by(IncidentEvidenceLink.created_at.asc())
    ).all()
    linked_evidence = [
        IncidentEvidenceLinkResponse(
            id=link.id,
            evidence_id=ev.id,
            organization_id=ev.organization_id,
            ticket_id=ev.ticket_id,
            title=ev.title,
            category=ev.category,
            visibility=ev.visibility,
            linked_at=link.created_at,
        )
        for link, ev in evidence_rows
    ]

    timeline_rows = db.scalars(
        select(IncidentTimelineEvent)
        .options(selectinload(IncidentTimelineEvent.actor))
        .where(IncidentTimelineEvent.incident_id == incident.id)
        .order_by(IncidentTimelineEvent.created_at.asc())
    ).all()

    cust_org_filter = (
        IncidentCustomerUpdate.organization_id.in_(authorized_orgs)
        if authorized_orgs
        else false()
    )
    cust_updates = db.execute(
        select(IncidentCustomerUpdate, Organization.name)
        .join(Organization, Organization.id == IncidentCustomerUpdate.organization_id)
        .where(
            IncidentCustomerUpdate.incident_id == incident.id,
            cust_org_filter,
        )
        .order_by(IncidentCustomerUpdate.published_at.desc())
    ).all()

    linked_problem_ids = list(
        db.scalars(
            select(ProblemIncidentLink.problem_id).where(
                ProblemIncidentLink.incident_id == incident.id
            )
        ).all()
    )

    pir = db.scalar(
        select(PostIncidentReview)
        .options(selectinload(PostIncidentReview.actions).selectinload(PostIncidentActionItem.owner))
        .where(PostIncidentReview.incident_id == incident.id)
    )

    active_ticket_count = sum(1 for item in linked_tickets if item.unlinked_at is None)

    return IncidentDetailResponse(
        id=incident.id,
        reference=incident.reference,
        title=incident.title,
        description=incident.description,
        severity=incident.severity,
        status=incident.status,
        category=incident.category,
        affected_services=list(incident.affected_services_json or []),
        impact_description=incident.impact_description,
        mitigation_summary=incident.mitigation_summary,
        is_shared=incident.is_shared,
        started_at=incident.started_at,
        detected_at=incident.detected_at,
        mitigated_at=incident.mitigated_at,
        resolved_at=incident.resolved_at,
        closed_at=incident.closed_at,
        owner_user_id=incident.owner_user_id,
        owner_name=incident.owner.display_name if incident.owner else None,
        commander_user_id=incident.commander_user_id,
        commander_name=incident.commander.display_name if incident.commander else None,
        created_by_user_id=incident.created_by_user_id,
        organization_count=len(org_links),
        linked_ticket_count=active_ticket_count,
        created_at=incident.created_at,
        updated_at=incident.updated_at,
        organizations=[
            IncidentOrganizationResponse(
                id=link.id,
                organization_id=link.organization_id,
                organization_name=link.organization.name,
                organization_slug=link.organization.slug,
                added_by_user_id=link.added_by_user_id,
                created_at=link.created_at,
            )
            for link in org_links
        ],
        linked_tickets=linked_tickets,
        linked_evidence=linked_evidence,
        timeline=[
            IncidentTimelineEventResponse(
                id=ev.id,
                incident_id=ev.incident_id,
                actor_user_id=ev.actor_user_id,
                actor_name=ev.actor.display_name if ev.actor else None,
                event_type=ev.event_type,
                visibility=ev.visibility,
                summary=ev.summary,
                body=ev.body,
                metadata_json=ev.metadata_json or {},
                created_at=ev.created_at,
            )
            for ev in timeline_rows
        ],
        customer_updates=[
            IncidentCustomerUpdateResponse(
                id=upd.id,
                incident_id=upd.incident_id,
                incident_reference=incident.reference,
                incident_severity=incident.severity,
                organization_id=upd.organization_id,
                organization_name=org_name,
                title=upd.title,
                body=upd.body,
                status_snapshot=upd.status_snapshot,
                published_at=upd.published_at,
            )
            for upd, org_name in cust_updates
        ],
        linked_problem_ids=linked_problem_ids,
        post_incident_review=_serialize_pir(pir),
    )


def create_incident(
    db: Session,
    *,
    user: User,
    payload: IncidentCreateRequest,
) -> IncidentDetailResponse:
    authorized_orgs = set(list_authorized_support_organization_ids(db, user=user))
    unique_org_ids = list(dict.fromkeys(payload.organization_ids))
    for org_id in unique_org_ids:
        if org_id not in authorized_orgs:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more organizations were not found in your authorized scope.",
            )
    _validate_internal_assignee(db, payload.owner_user_id)
    _validate_internal_assignee(db, payload.commander_user_id)

    incident = Incident(
        reference=_generate_reference("INC"),
        title=payload.title.strip(),
        description=payload.description.strip(),
        severity=payload.severity.value,
        status=IncidentStatus.DETECTED.value,
        category=payload.category.strip(),
        affected_services_json=[item.strip() for item in payload.affected_services if item.strip()],
        impact_description=payload.impact_description,
        is_shared=payload.is_shared or len(unique_org_ids) > 1,
        started_at=payload.started_at,
        detected_at=_utc_now(),
        owner_user_id=payload.owner_user_id,
        commander_user_id=payload.commander_user_id,
        created_by_user_id=user.id,
    )
    db.add(incident)
    db.flush()

    for org_id in unique_org_ids:
        db.add(
            IncidentOrganization(
                incident_id=incident.id,
                organization_id=org_id,
                added_by_user_id=user.id,
            )
        )

    _record_incident_event(
        db,
        incident_id=incident.id,
        actor_user_id=user.id,
        event_type=IncidentEventType.INCIDENT_CREATED,
        summary=f"Incident {incident.reference} declared ({incident.severity})",
        metadata={
            "severity": incident.severity,
            "organization_ids": [str(org_id) for org_id in unique_org_ids],
        },
    )
    emit_incident_internal_event(
        db,
        incident=incident,
        event_type=NotificationEventType.INTERNAL_INCIDENT_CREATED,
        dedup_key=f"incident:{incident.id}:created",
    )
    db.commit()
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident.id)
    return build_incident_detail(db, incident=incident, authorized_orgs=authorized_orgs)


def list_incidents(
    db: Session,
    *,
    user: User,
    status_filter: IncidentStatus | None = None,
    severity_filter: IncidentSeverity | None = None,
    organization_id: uuid.UUID | None = None,
) -> list[IncidentSummaryResponse]:
    authorized_orgs = set(list_authorized_support_organization_ids(db, user=user))
    if organization_id is not None and organization_id not in authorized_orgs:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found in authorized scope.",
        )

    query = select(Incident).options(
        selectinload(Incident.owner),
        selectinload(Incident.commander),
    )
    if status_filter is not None:
        query = query.where(Incident.status == status_filter.value)
    if severity_filter is not None:
        query = query.where(Incident.severity == severity_filter.value)
    query = query.order_by(Incident.created_at.desc())

    incidents = list(db.scalars(query).all())
    if not incidents:
        return []

    incident_ids = [inc.id for inc in incidents]
    org_rows = db.execute(
        select(IncidentOrganization.incident_id, IncidentOrganization.organization_id).where(
            IncidentOrganization.incident_id.in_(incident_ids)
        )
    ).all()
    orgs_by_inc: dict[uuid.UUID, list[uuid.UUID]] = {}
    for inc_id, org_id in org_rows:
        orgs_by_inc.setdefault(inc_id, []).append(org_id)

    ticket_org_filter = (
        IncidentTicketLink.organization_id.in_(authorized_orgs)
        if authorized_orgs
        else false()
    )
    ticket_counts = {
        row[0]: int(row[1])
        for row in db.execute(
            select(IncidentTicketLink.incident_id, func.count(IncidentTicketLink.id))
            .where(
                IncidentTicketLink.incident_id.in_(incident_ids),
                IncidentTicketLink.unlinked_at.is_(None),
                ticket_org_filter,
            )
            .group_by(IncidentTicketLink.incident_id)
        ).all()
    }

    results: list[IncidentSummaryResponse] = []
    for inc in incidents:
        linked_orgs = orgs_by_inc.get(inc.id, [])
        if linked_orgs and not any(org_id in authorized_orgs for org_id in linked_orgs):
            continue
        if organization_id is not None and organization_id not in linked_orgs:
            continue
        visible_org_count = sum(1 for org_id in linked_orgs if org_id in authorized_orgs)
        results.append(
            IncidentSummaryResponse(
                id=inc.id,
                reference=inc.reference,
                title=inc.title,
                severity=inc.severity,
                status=inc.status,
                category=inc.category,
                affected_services=list(inc.affected_services_json or []),
                is_shared=inc.is_shared,
                detected_at=inc.detected_at,
                resolved_at=inc.resolved_at,
                owner_user_id=inc.owner_user_id,
                owner_name=inc.owner.display_name if inc.owner else None,
                commander_user_id=inc.commander_user_id,
                commander_name=inc.commander.display_name if inc.commander else None,
                organization_count=visible_org_count,
                linked_ticket_count=ticket_counts.get(inc.id, 0),
                created_at=inc.created_at,
                updated_at=inc.updated_at,
            )
        )
    return results


def get_incident_detail(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
) -> IncidentDetailResponse:
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident_id)
    return build_incident_detail(db, incident=incident, authorized_orgs=authorized_orgs)


def update_incident(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
    payload: IncidentUpdateRequest,
) -> IncidentDetailResponse:
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident_id)
    if payload.title is not None:
        incident.title = payload.title.strip()
    if payload.description is not None:
        incident.description = payload.description.strip()
    if payload.category is not None:
        incident.category = payload.category.strip()
    if payload.affected_services is not None:
        incident.affected_services_json = [
            s.strip() for s in payload.affected_services if s.strip()
        ]
    if payload.impact_description is not None:
        incident.impact_description = payload.impact_description
    if payload.mitigation_summary is not None:
        incident.mitigation_summary = payload.mitigation_summary
    if payload.is_shared is not None:
        incident.is_shared = payload.is_shared
    if payload.started_at is not None:
        incident.started_at = payload.started_at

    _record_incident_event(
        db,
        incident_id=incident.id,
        actor_user_id=user.id,
        event_type=IncidentEventType.MITIGATION_UPDATED,
        summary="Incident metadata updated",
    )
    db.commit()
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident.id)
    return build_incident_detail(db, incident=incident, authorized_orgs=authorized_orgs)


def transition_incident(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
    payload: IncidentTransitionRequest,
) -> IncidentDetailResponse:
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident_id)
    current = IncidentStatus(incident.status)
    target = payload.status
    if target == current:
        return build_incident_detail(db, incident=incident, authorized_orgs=authorized_orgs)
    if target not in _INCIDENT_TRANSITIONS[current]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid incident status transition from {current.value} to {target.value}.",
        )

    is_reopen = current in {IncidentStatus.RESOLVED, IncidentStatus.CLOSED}
    if is_reopen and (not payload.justification or len(payload.justification.strip()) < 3):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reopening a resolved or closed incident requires a justification.",
        )

    now = _utc_now()
    incident.status = target.value
    if payload.mitigation_summary:
        incident.mitigation_summary = payload.mitigation_summary
    if (
        target in {IncidentStatus.MITIGATING, IncidentStatus.MONITORING}
        and incident.mitigated_at is None
    ):
        incident.mitigated_at = now
    if target == IncidentStatus.RESOLVED:
        incident.resolved_at = now
    elif target == IncidentStatus.CLOSED:
        incident.closed_at = now
    elif is_reopen:
        incident.resolved_at = None
        incident.closed_at = None

    _record_incident_event(
        db,
        incident_id=incident.id,
        actor_user_id=user.id,
        event_type=IncidentEventType.STATUS_CHANGED,
        summary=(
            f"Incident reopened from {current.value} to {target.value}"
            if is_reopen
            else f"Status changed from {current.value} to {target.value}"
        ),
        body=payload.justification,
        metadata={"from_status": current.value, "to_status": target.value, "reopened": is_reopen},
    )
    db.commit()
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident.id)
    return build_incident_detail(db, incident=incident, authorized_orgs=authorized_orgs)


def change_incident_severity(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
    payload: IncidentSeverityChangeRequest,
) -> IncidentDetailResponse:
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident_id)
    previous = incident.severity
    incident.severity = payload.severity.value
    _record_incident_event(
        db,
        incident_id=incident.id,
        actor_user_id=user.id,
        event_type=IncidentEventType.SEVERITY_CHANGED,
        summary=f"Severity changed from {previous} to {payload.severity.value}",
        body=payload.reason,
        metadata={"from_severity": previous, "to_severity": payload.severity.value},
    )
    emit_incident_internal_event(
        db,
        incident=incident,
        event_type=NotificationEventType.INTERNAL_INCIDENT_SEVERITY_CHANGED,
        dedup_key=f"incident:{incident.id}:severity:{payload.severity.value}:{_utc_now().isoformat()}",
    )
    db.commit()
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident.id)
    return build_incident_detail(db, incident=incident, authorized_orgs=authorized_orgs)


def assign_incident(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
    payload: IncidentAssignRequest,
) -> IncidentDetailResponse:
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident_id)
    if payload.owner_user_id is not None:
        _validate_internal_assignee(db, payload.owner_user_id)
        incident.owner_user_id = payload.owner_user_id
    if payload.commander_user_id is not None:
        _validate_internal_assignee(db, payload.commander_user_id)
        incident.commander_user_id = payload.commander_user_id

    _record_incident_event(
        db,
        incident_id=incident.id,
        actor_user_id=user.id,
        event_type=IncidentEventType.OWNER_ASSIGNED,
        summary="Incident owner / commander assignment updated",
        metadata={
            "owner_user_id": str(incident.owner_user_id) if incident.owner_user_id else None,
            "commander_user_id": (
                str(incident.commander_user_id) if incident.commander_user_id else None
            ),
        },
    )
    db.commit()
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident.id)
    return build_incident_detail(db, incident=incident, authorized_orgs=authorized_orgs)


def add_incident_organization(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
    organization_id: uuid.UUID,
) -> IncidentDetailResponse:
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident_id)
    if organization_id not in authorized_orgs:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found in authorized scope.",
        )
    existing = db.scalar(
        select(IncidentOrganization).where(
            IncidentOrganization.incident_id == incident.id,
            IncidentOrganization.organization_id == organization_id,
        )
    )
    if existing is None:
        db.add(
            IncidentOrganization(
                incident_id=incident.id,
                organization_id=organization_id,
                added_by_user_id=user.id,
            )
        )
        org_count = db.scalar(
            select(func.count(IncidentOrganization.id)).where(
                IncidentOrganization.incident_id == incident.id
            )
        )
        if (org_count or 0) >= 1:
            incident.is_shared = True
        _record_incident_event(
            db,
            incident_id=incident.id,
            actor_user_id=user.id,
            event_type=IncidentEventType.ORGANIZATION_LINKED,
            summary="Organization associated with incident",
            metadata={"organization_id": str(organization_id)},
        )
        db.commit()
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident.id)
    return build_incident_detail(db, incident=incident, authorized_orgs=authorized_orgs)


def link_ticket_to_incident(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
    ticket_id: uuid.UUID,
) -> IncidentDetailResponse:
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident_id)
    _, ticket = resolve_ticket_in_authorized_scope(db, user=user, ticket_id=ticket_id)

    active_link = db.scalar(
        select(IncidentTicketLink).where(
            IncidentTicketLink.incident_id == incident.id,
            IncidentTicketLink.ticket_id == ticket.id,
            IncidentTicketLink.unlinked_at.is_(None),
        )
    )
    if active_link is None:
        db.add(
            IncidentTicketLink(
                incident_id=incident.id,
                organization_id=ticket.organization_id,
                ticket_id=ticket.id,
                linked_by_user_id=user.id,
            )
        )
        existing_org = db.scalar(
            select(IncidentOrganization).where(
                IncidentOrganization.incident_id == incident.id,
                IncidentOrganization.organization_id == ticket.organization_id,
            )
        )
        if existing_org is None:
            db.add(
                IncidentOrganization(
                    incident_id=incident.id,
                    organization_id=ticket.organization_id,
                    added_by_user_id=user.id,
                )
            )
        _record_incident_event(
            db,
            incident_id=incident.id,
            actor_user_id=user.id,
            event_type=IncidentEventType.TICKET_LINKED,
            summary=f"Linked ticket {ticket.reference}",
            metadata={"ticket_id": str(ticket.id), "organization_id": str(ticket.organization_id)},
        )
        db.commit()
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident.id)
    return build_incident_detail(db, incident=incident, authorized_orgs=authorized_orgs)


def unlink_ticket_from_incident(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
    ticket_id: uuid.UUID,
    reason: str,
) -> IncidentDetailResponse:
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident_id)
    _, ticket = resolve_ticket_in_authorized_scope(db, user=user, ticket_id=ticket_id)
    active_link = db.scalar(
        select(IncidentTicketLink).where(
            IncidentTicketLink.incident_id == incident.id,
            IncidentTicketLink.ticket_id == ticket.id,
            IncidentTicketLink.unlinked_at.is_(None),
        )
    )
    if active_link is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active ticket link not found.",
        )
    active_link.unlinked_at = _utc_now()
    active_link.unlink_reason = reason.strip()
    _record_incident_event(
        db,
        incident_id=incident.id,
        actor_user_id=user.id,
        event_type=IncidentEventType.TICKET_UNLINKED,
        summary=f"Unlinked ticket {ticket.reference}",
        body=reason.strip(),
        metadata={"ticket_id": str(ticket.id)},
    )
    db.commit()
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident.id)
    return build_incident_detail(db, incident=incident, authorized_orgs=authorized_orgs)


def link_evidence_to_incident(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
    evidence_id: uuid.UUID,
) -> IncidentDetailResponse:
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident_id)
    evidence = db.scalar(
        select(InvestigationEvidence).where(InvestigationEvidence.id == evidence_id)
    )
    if evidence is None or evidence.organization_id not in authorized_orgs:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found.")

    existing = db.scalar(
        select(IncidentEvidenceLink).where(
            IncidentEvidenceLink.incident_id == incident.id,
            IncidentEvidenceLink.evidence_id == evidence.id,
        )
    )
    if existing is None:
        db.add(
            IncidentEvidenceLink(
                incident_id=incident.id,
                organization_id=evidence.organization_id,
                evidence_id=evidence.id,
                linked_by_user_id=user.id,
            )
        )
        _record_incident_event(
            db,
            incident_id=incident.id,
            actor_user_id=user.id,
            event_type=IncidentEventType.EVIDENCE_LINKED,
            summary=f"Linked investigation evidence: {evidence.title}",
            metadata={"evidence_id": str(evidence.id)},
        )
        db.commit()
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident.id)
    return build_incident_detail(db, incident=incident, authorized_orgs=authorized_orgs)


def add_incident_internal_note(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
    payload: IncidentNoteCreateRequest,
) -> IncidentDetailResponse:
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident_id)
    _record_incident_event(
        db,
        incident_id=incident.id,
        actor_user_id=user.id,
        event_type=IncidentEventType.INTERNAL_UPDATE_ADDED,
        visibility=TicketMessageVisibility.INTERNAL_NOTE,
        summary=payload.summary.strip(),
        body=payload.body.strip(),
    )
    db.commit()
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident.id)
    return build_incident_detail(db, incident=incident, authorized_orgs=authorized_orgs)


def publish_incident_customer_update(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
    payload: IncidentCustomerUpdatePublishRequest,
) -> IncidentDetailResponse:
    if not payload.confirm_customer_visible:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit customer-visible confirmation is required before publishing.",
        )

    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident_id)
    associated_orgs = set(
        db.scalars(
            select(IncidentOrganization.organization_id).where(
                IncidentOrganization.incident_id == incident.id
            )
        ).all()
    )
    target_orgs = list(dict.fromkeys(payload.organization_ids))
    for org_id in target_orgs:
        if org_id not in authorized_orgs or org_id not in associated_orgs:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "All target organizations must be associated with the incident "
                    "and in your authorized scope."
                ),
            )

    now = _utc_now()
    for org_id in target_orgs:
        db.add(
            IncidentCustomerUpdate(
                incident_id=incident.id,
                organization_id=org_id,
                published_by_user_id=user.id,
                title=payload.title.strip(),
                body=payload.body.strip(),
                status_snapshot=incident.status,
                published_at=now,
            )
        )

    _record_incident_event(
        db,
        incident_id=incident.id,
        actor_user_id=user.id,
        event_type=IncidentEventType.CUSTOMER_UPDATE_PUBLISHED,
        visibility=TicketMessageVisibility.CUSTOMER_REPLY,
        summary=f"Published customer update: {payload.title.strip()}",
        body=payload.body.strip(),
        metadata={"organization_ids": [str(org_id) for org_id in target_orgs]},
    )
    emit_incident_customer_update(
        db,
        incident=incident,
        organization_ids=target_orgs,
        update_seq=now.isoformat(),
        is_announcement=(incident.status in {"declared", "investigating"}),
    )
    db.commit()
    incident, authorized_orgs = _get_authorized_incident(db, user=user, incident_id=incident.id)
    return build_incident_detail(db, incident=incident, authorized_orgs=authorized_orgs)


def list_customer_incident_updates(
    db: Session,
    *,
    tenant_context: TenantContext,
) -> list[IncidentCustomerUpdateResponse]:
    """Return strictly tenant-scoped customer-visible incident updates for the active org."""
    rows = db.execute(
        select(IncidentCustomerUpdate, Incident)
        .join(Incident, Incident.id == IncidentCustomerUpdate.incident_id)
        .where(IncidentCustomerUpdate.organization_id == tenant_context.organization_id)
        .order_by(IncidentCustomerUpdate.published_at.desc())
    ).all()
    return [
        IncidentCustomerUpdateResponse(
            id=upd.id,
            incident_id=upd.incident_id,
            incident_reference=inc.reference,
            incident_severity=inc.severity,
            organization_id=upd.organization_id,
            organization_name=None,
            title=upd.title,
            body=upd.body,
            status_snapshot=upd.status_snapshot,
            published_at=upd.published_at,
        )
        for upd, inc in rows
    ]


# ---------------------------------------------------------------------------
# Problem Management
# ---------------------------------------------------------------------------


def _get_authorized_problem(
    db: Session,
    *,
    user: User,
    problem_id: uuid.UUID,
) -> tuple[Problem, set[uuid.UUID]]:
    problem = db.scalar(
        select(Problem).options(selectinload(Problem.owner)).where(Problem.id == problem_id)
    )
    if problem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Problem not found.")
    authorized_orgs = set(list_authorized_support_organization_ids(db, user=user))
    return problem, authorized_orgs


def build_problem_detail(
    db: Session,
    *,
    problem: Problem,
    authorized_orgs: set[uuid.UUID],
) -> ProblemDetailResponse:
    inc_rows = db.execute(
        select(ProblemIncidentLink, Incident)
        .join(Incident, Incident.id == ProblemIncidentLink.incident_id)
        .where(ProblemIncidentLink.problem_id == problem.id)
        .order_by(ProblemIncidentLink.created_at.asc())
    ).all()

    linked_incidents = [
        ProblemLinkedIncidentResponse(
            incident_id=inc.id,
            reference=inc.reference,
            title=inc.title,
            severity=inc.severity,
            status=inc.status,
            linked_at=link.created_at,
        )
        for link, inc in inc_rows
    ]

    ticket_org_filter = (
        ProblemTicketLink.organization_id.in_(authorized_orgs) if authorized_orgs else false()
    )
    ticket_rows = db.execute(
        select(ProblemTicketLink, Ticket)
        .join(Ticket, Ticket.id == ProblemTicketLink.ticket_id)
        .where(
            ProblemTicketLink.problem_id == problem.id,
            ticket_org_filter,
        )
        .order_by(ProblemTicketLink.created_at.asc())
    ).all()
    linked_tickets = _build_linked_ticket_responses(
        db,
        links=[
            (link.id, ticket, link.created_at, None, None)
            for link, ticket in ticket_rows
        ],
    )

    ev_org_filter = (
        ProblemEvidenceLink.organization_id.in_(authorized_orgs) if authorized_orgs else false()
    )
    evidence_rows = db.execute(
        select(ProblemEvidenceLink, InvestigationEvidence)
        .join(InvestigationEvidence, InvestigationEvidence.id == ProblemEvidenceLink.evidence_id)
        .where(
            ProblemEvidenceLink.problem_id == problem.id,
            ev_org_filter,
        )
        .order_by(ProblemEvidenceLink.created_at.asc())
    ).all()
    linked_evidence = [
        IncidentEvidenceLinkResponse(
            id=link.id,
            evidence_id=ev.id,
            organization_id=ev.organization_id,
            ticket_id=ev.ticket_id,
            title=ev.title,
            category=ev.category,
            visibility=ev.visibility,
            linked_at=link.created_at,
        )
        for link, ev in evidence_rows
    ]

    timeline_rows = db.scalars(
        select(ProblemTimelineEvent)
        .options(selectinload(ProblemTimelineEvent.actor))
        .where(ProblemTimelineEvent.problem_id == problem.id)
        .order_by(ProblemTimelineEvent.created_at.asc())
    ).all()

    return ProblemDetailResponse(
        id=problem.id,
        reference=problem.reference,
        title=problem.title,
        description=problem.description,
        status=problem.status,
        priority=problem.priority,
        category=problem.category,
        has_confirmed_root_cause=bool(problem.confirmed_root_cause),
        has_workaround=bool(problem.workaround),
        suspected_root_cause=problem.suspected_root_cause,
        confirmed_root_cause=problem.confirmed_root_cause,
        root_cause_confirmed_at=problem.root_cause_confirmed_at,
        workaround=problem.workaround,
        permanent_corrective_action=problem.permanent_corrective_action,
        owner_user_id=problem.owner_user_id,
        owner_name=problem.owner.display_name if problem.owner else None,
        created_by_user_id=problem.created_by_user_id,
        linked_incident_count=len(linked_incidents),
        linked_ticket_count=len(linked_tickets),
        detected_at=problem.detected_at,
        resolved_at=problem.resolved_at,
        closed_at=problem.closed_at,
        created_at=problem.created_at,
        updated_at=problem.updated_at,
        linked_incidents=linked_incidents,
        linked_tickets=linked_tickets,
        linked_evidence=linked_evidence,
        timeline=[
            ProblemTimelineEventResponse(
                id=ev.id,
                problem_id=ev.problem_id,
                actor_user_id=ev.actor_user_id,
                actor_name=ev.actor.display_name if ev.actor else None,
                event_type=ev.event_type,
                summary=ev.summary,
                metadata_json=ev.metadata_json or {},
                created_at=ev.created_at,
            )
            for ev in timeline_rows
        ],
    )


def create_problem(
    db: Session,
    *,
    user: User,
    payload: ProblemCreateRequest,
) -> ProblemDetailResponse:
    _validate_internal_assignee(db, payload.owner_user_id)
    problem = Problem(
        reference=_generate_reference("PRB"),
        title=payload.title.strip(),
        description=payload.description.strip(),
        status=ProblemStatus.NEW.value,
        priority=payload.priority.value,
        category=payload.category.strip(),
        suspected_root_cause=payload.suspected_root_cause,
        workaround=payload.workaround,
        owner_user_id=payload.owner_user_id,
        created_by_user_id=user.id,
        detected_at=_utc_now(),
    )
    db.add(problem)
    db.flush()
    _record_problem_event(
        db,
        problem_id=problem.id,
        actor_user_id=user.id,
        event_type=ProblemEventType.PROBLEM_CREATED,
        summary=f"Problem {problem.reference} created ({problem.priority})",
    )
    db.commit()
    problem, authorized_orgs = _get_authorized_problem(db, user=user, problem_id=problem.id)
    return build_problem_detail(db, problem=problem, authorized_orgs=authorized_orgs)


def list_problems(
    db: Session,
    *,
    user: User,
    status_filter: ProblemStatus | None = None,
) -> list[ProblemSummaryResponse]:
    authorized_orgs = set(list_authorized_support_organization_ids(db, user=user))
    query = select(Problem).options(selectinload(Problem.owner))
    if status_filter is not None:
        query = query.where(Problem.status == status_filter.value)
    problems = list(db.scalars(query.order_by(Problem.created_at.desc())).all())
    if not problems:
        return []
    problem_ids = [p.id for p in problems]
    inc_counts = {
        row[0]: int(row[1])
        for row in db.execute(
            select(ProblemIncidentLink.problem_id, func.count(ProblemIncidentLink.id))
            .where(ProblemIncidentLink.problem_id.in_(problem_ids))
            .group_by(ProblemIncidentLink.problem_id)
        ).all()
    }
    ticket_org_filter = (
        ProblemTicketLink.organization_id.in_(authorized_orgs) if authorized_orgs else false()
    )
    ticket_counts = {
        row[0]: int(row[1])
        for row in db.execute(
            select(ProblemTicketLink.problem_id, func.count(ProblemTicketLink.id))
            .where(
                ProblemTicketLink.problem_id.in_(problem_ids),
                ticket_org_filter,
            )
            .group_by(ProblemTicketLink.problem_id)
        ).all()
    }
    return [
        ProblemSummaryResponse(
            id=p.id,
            reference=p.reference,
            title=p.title,
            status=p.status,
            priority=p.priority,
            category=p.category,
            has_confirmed_root_cause=bool(p.confirmed_root_cause),
            has_workaround=bool(p.workaround),
            owner_user_id=p.owner_user_id,
            owner_name=p.owner.display_name if p.owner else None,
            linked_incident_count=inc_counts.get(p.id, 0),
            linked_ticket_count=ticket_counts.get(p.id, 0),
            detected_at=p.detected_at,
            resolved_at=p.resolved_at,
            created_at=p.created_at,
            updated_at=p.updated_at,
        )
        for p in problems
    ]


def get_problem_detail(
    db: Session,
    *,
    user: User,
    problem_id: uuid.UUID,
) -> ProblemDetailResponse:
    problem, authorized_orgs = _get_authorized_problem(db, user=user, problem_id=problem_id)
    return build_problem_detail(db, problem=problem, authorized_orgs=authorized_orgs)


def update_problem(
    db: Session,
    *,
    user: User,
    problem_id: uuid.UUID,
    payload: ProblemUpdateRequest,
) -> ProblemDetailResponse:
    problem, authorized_orgs = _get_authorized_problem(db, user=user, problem_id=problem_id)
    if payload.owner_user_id is not None:
        _validate_internal_assignee(db, payload.owner_user_id)
        problem.owner_user_id = payload.owner_user_id
    if payload.title is not None:
        problem.title = payload.title.strip()
    if payload.description is not None:
        problem.description = payload.description.strip()
    if payload.priority is not None:
        problem.priority = payload.priority.value
    if payload.category is not None:
        problem.category = payload.category.strip()
    if payload.suspected_root_cause is not None:
        problem.suspected_root_cause = payload.suspected_root_cause
    if payload.confirmed_root_cause is not None and payload.confirmed_root_cause.strip():
        problem.confirmed_root_cause = payload.confirmed_root_cause.strip()
        problem.root_cause_confirmed_at = _utc_now()
        problem.root_cause_confirmed_by_user_id = user.id
        _record_problem_event(
            db,
            problem_id=problem.id,
            actor_user_id=user.id,
            event_type=ProblemEventType.ROOT_CAUSE_CONFIRMED,
            summary="Confirmed root cause documented",
        )
    if payload.workaround is not None:
        problem.workaround = payload.workaround
        _record_problem_event(
            db,
            problem_id=problem.id,
            actor_user_id=user.id,
            event_type=ProblemEventType.WORKAROUND_UPDATED,
            summary="Workaround updated",
        )
    if payload.permanent_corrective_action is not None:
        problem.permanent_corrective_action = payload.permanent_corrective_action
        _record_problem_event(
            db,
            problem_id=problem.id,
            actor_user_id=user.id,
            event_type=ProblemEventType.CORRECTIVE_ACTION_UPDATED,
            summary="Permanent corrective action updated",
        )

    db.commit()
    problem, authorized_orgs = _get_authorized_problem(db, user=user, problem_id=problem.id)
    return build_problem_detail(db, problem=problem, authorized_orgs=authorized_orgs)


def transition_problem(
    db: Session,
    *,
    user: User,
    problem_id: uuid.UUID,
    payload: ProblemTransitionRequest,
) -> ProblemDetailResponse:
    problem, authorized_orgs = _get_authorized_problem(db, user=user, problem_id=problem_id)
    current = ProblemStatus(problem.status)
    target = payload.status
    if target == current:
        return build_problem_detail(db, problem=problem, authorized_orgs=authorized_orgs)
    if target not in _PROBLEM_TRANSITIONS[current]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid problem status transition from {current.value} to {target.value}.",
        )
    if target == ProblemStatus.ROOT_CAUSE_IDENTIFIED and not problem.confirmed_root_cause:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmed root cause must be recorded before marking root_cause_identified.",
        )

    is_reopen = current in {ProblemStatus.RESOLVED, ProblemStatus.CLOSED}
    if is_reopen and (not payload.justification or len(payload.justification.strip()) < 3):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reopening a resolved or closed problem requires a justification.",
        )

    now = _utc_now()
    problem.status = target.value
    if target == ProblemStatus.RESOLVED:
        problem.resolved_at = now
    elif target == ProblemStatus.CLOSED:
        problem.closed_at = now
    elif is_reopen:
        problem.resolved_at = None
        problem.closed_at = None

    _record_problem_event(
        db,
        problem_id=problem.id,
        actor_user_id=user.id,
        event_type=ProblemEventType.STATUS_CHANGED,
        summary=f"Status changed from {current.value} to {target.value}",
        metadata={"from_status": current.value, "to_status": target.value},
    )
    db.commit()
    problem, authorized_orgs = _get_authorized_problem(db, user=user, problem_id=problem.id)
    return build_problem_detail(db, problem=problem, authorized_orgs=authorized_orgs)


def link_incident_to_problem(
    db: Session,
    *,
    user: User,
    problem_id: uuid.UUID,
    incident_id: uuid.UUID,
) -> ProblemDetailResponse:
    problem, authorized_orgs = _get_authorized_problem(db, user=user, problem_id=problem_id)
    incident, _ = _get_authorized_incident(db, user=user, incident_id=incident_id)
    existing = db.scalar(
        select(ProblemIncidentLink).where(
            ProblemIncidentLink.problem_id == problem.id,
            ProblemIncidentLink.incident_id == incident.id,
        )
    )
    if existing is None:
        db.add(
            ProblemIncidentLink(
                problem_id=problem.id,
                incident_id=incident.id,
                linked_by_user_id=user.id,
            )
        )
        _record_problem_event(
            db,
            problem_id=problem.id,
            actor_user_id=user.id,
            event_type=ProblemEventType.INCIDENT_LINKED,
            summary=f"Linked incident {incident.reference}",
            metadata={"incident_id": str(incident.id)},
        )
        _record_incident_event(
            db,
            incident_id=incident.id,
            actor_user_id=user.id,
            event_type=IncidentEventType.PROBLEM_LINKED,
            summary=f"Linked to problem {problem.reference}",
            metadata={"problem_id": str(problem.id)},
        )
        db.commit()
    problem, authorized_orgs = _get_authorized_problem(db, user=user, problem_id=problem.id)
    return build_problem_detail(db, problem=problem, authorized_orgs=authorized_orgs)


def link_ticket_to_problem(
    db: Session,
    *,
    user: User,
    problem_id: uuid.UUID,
    ticket_id: uuid.UUID,
) -> ProblemDetailResponse:
    problem, authorized_orgs = _get_authorized_problem(db, user=user, problem_id=problem_id)
    _, ticket = resolve_ticket_in_authorized_scope(db, user=user, ticket_id=ticket_id)
    existing = db.scalar(
        select(ProblemTicketLink).where(
            ProblemTicketLink.problem_id == problem.id,
            ProblemTicketLink.ticket_id == ticket.id,
        )
    )
    if existing is None:
        db.add(
            ProblemTicketLink(
                problem_id=problem.id,
                organization_id=ticket.organization_id,
                ticket_id=ticket.id,
                linked_by_user_id=user.id,
            )
        )
        _record_problem_event(
            db,
            problem_id=problem.id,
            actor_user_id=user.id,
            event_type=ProblemEventType.TICKET_LINKED,
            summary=f"Linked ticket {ticket.reference}",
            metadata={"ticket_id": str(ticket.id)},
        )
        db.commit()
    problem, authorized_orgs = _get_authorized_problem(db, user=user, problem_id=problem.id)
    return build_problem_detail(db, problem=problem, authorized_orgs=authorized_orgs)


def link_evidence_to_problem(
    db: Session,
    *,
    user: User,
    problem_id: uuid.UUID,
    evidence_id: uuid.UUID,
) -> ProblemDetailResponse:
    problem, authorized_orgs = _get_authorized_problem(db, user=user, problem_id=problem_id)
    evidence = db.scalar(
        select(InvestigationEvidence).where(InvestigationEvidence.id == evidence_id)
    )
    if evidence is None or evidence.organization_id not in authorized_orgs:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found.")
    existing = db.scalar(
        select(ProblemEvidenceLink).where(
            ProblemEvidenceLink.problem_id == problem.id,
            ProblemEvidenceLink.evidence_id == evidence.id,
        )
    )
    if existing is None:
        db.add(
            ProblemEvidenceLink(
                problem_id=problem.id,
                organization_id=evidence.organization_id,
                evidence_id=evidence.id,
                linked_by_user_id=user.id,
            )
        )
        _record_problem_event(
            db,
            problem_id=problem.id,
            actor_user_id=user.id,
            event_type=ProblemEventType.EVIDENCE_LINKED,
            summary=f"Linked evidence: {evidence.title}",
            metadata={"evidence_id": str(evidence.id)},
        )
        db.commit()
    problem, authorized_orgs = _get_authorized_problem(db, user=user, problem_id=problem.id)
    return build_problem_detail(db, problem=problem, authorized_orgs=authorized_orgs)


# ---------------------------------------------------------------------------
# Post-Incident Reviews (PIR)
# ---------------------------------------------------------------------------


def _require_pir_response(review: PostIncidentReview | None) -> PostIncidentReviewResponse:
    serialized = _serialize_pir(review)
    if serialized is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PIR not found.")
    return serialized


def upsert_post_incident_review(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
    payload: PostIncidentReviewUpsertRequest,
) -> PostIncidentReviewResponse:
    incident, _ = _get_authorized_incident(db, user=user, incident_id=incident_id)
    review = db.scalar(
        select(PostIncidentReview)
        .options(selectinload(PostIncidentReview.actions).selectinload(PostIncidentActionItem.owner))
        .where(PostIncidentReview.incident_id == incident.id)
    )
    if review is None:
        review = PostIncidentReview(
            incident_id=incident.id,
            status=PostIncidentReviewStatus.DRAFT.value,
            summary=payload.summary.strip(),
            customer_service_impact=payload.customer_service_impact.strip(),
            timeline_summary=payload.timeline_summary.strip(),
            detection_method=payload.detection_method.strip(),
            root_cause=payload.root_cause,
            contributing_factors=payload.contributing_factors,
            what_went_well=payload.what_went_well,
            what_went_poorly=payload.what_went_poorly,
            author_user_id=user.id,
        )
        db.add(review)
        _record_incident_event(
            db,
            incident_id=incident.id,
            actor_user_id=user.id,
            event_type=IncidentEventType.POSTMORTEM_CREATED,
            summary="Post-Incident Review draft created",
        )
    else:
        if review.status not in {
            PostIncidentReviewStatus.DRAFT.value,
            PostIncidentReviewStatus.REJECTED.value,
        }:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="PIR can only be edited while in draft or rejected state.",
            )
        review.status = PostIncidentReviewStatus.DRAFT.value
        review.summary = payload.summary.strip()
        review.customer_service_impact = payload.customer_service_impact.strip()
        review.timeline_summary = payload.timeline_summary.strip()
        review.detection_method = payload.detection_method.strip()
        review.root_cause = payload.root_cause
        review.contributing_factors = payload.contributing_factors
        review.what_went_well = payload.what_went_well
        review.what_went_poorly = payload.what_went_poorly

    db.commit()
    db.refresh(review)
    review = db.scalar(
        select(PostIncidentReview)
        .options(selectinload(PostIncidentReview.actions).selectinload(PostIncidentActionItem.owner))
        .where(PostIncidentReview.id == review.id)
    )
    return _require_pir_response(review)


def submit_post_incident_review(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
) -> PostIncidentReviewResponse:
    incident, _ = _get_authorized_incident(db, user=user, incident_id=incident_id)
    review = db.scalar(
        select(PostIncidentReview)
        .options(selectinload(PostIncidentReview.actions).selectinload(PostIncidentActionItem.owner))
        .where(PostIncidentReview.incident_id == incident.id)
    )
    if review is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PIR not found.")
    if review.status != PostIncidentReviewStatus.DRAFT.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only draft PIRs can be submitted for review.",
        )
    review.status = PostIncidentReviewStatus.IN_REVIEW.value
    review.submitted_at = _utc_now()
    _record_incident_event(
        db,
        incident_id=incident.id,
        actor_user_id=user.id,
        event_type=IncidentEventType.POSTMORTEM_SUBMITTED,
        summary="Post-Incident Review submitted for approval",
    )
    db.commit()
    db.refresh(review)
    return _require_pir_response(review)


def review_post_incident_review(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
    payload: PostIncidentReviewDecisionRequest,
) -> PostIncidentReviewResponse:
    incident, _ = _get_authorized_incident(db, user=user, incident_id=incident_id)
    review = db.scalar(
        select(PostIncidentReview)
        .options(selectinload(PostIncidentReview.actions).selectinload(PostIncidentActionItem.owner))
        .where(PostIncidentReview.incident_id == incident.id)
    )
    if review is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PIR not found.")
    if review.status != PostIncidentReviewStatus.IN_REVIEW.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PIRs in review can be approved or rejected.",
        )
    review.status = (
        PostIncidentReviewStatus.APPROVED.value
        if payload.decision == "approved"
        else PostIncidentReviewStatus.REJECTED.value
    )
    review.reviewer_user_id = user.id
    review.reviewed_at = _utc_now()
    review.review_notes = payload.review_notes
    _record_incident_event(
        db,
        incident_id=incident.id,
        actor_user_id=user.id,
        event_type=(
            IncidentEventType.POSTMORTEM_APPROVED
            if payload.decision == "approved"
            else IncidentEventType.POSTMORTEM_REJECTED
        ),
        summary=f"Post-Incident Review {payload.decision}",
        body=payload.review_notes,
    )
    db.commit()
    db.refresh(review)
    return _require_pir_response(review)


def publish_post_incident_review(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
) -> PostIncidentReviewResponse:
    incident, _ = _get_authorized_incident(db, user=user, incident_id=incident_id)
    review = db.scalar(
        select(PostIncidentReview)
        .options(selectinload(PostIncidentReview.actions).selectinload(PostIncidentActionItem.owner))
        .where(PostIncidentReview.incident_id == incident.id)
    )
    if review is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PIR not found.")
    if review.status != PostIncidentReviewStatus.APPROVED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="PIR must be approved before it can be published.",
        )
    review.status = PostIncidentReviewStatus.PUBLISHED.value
    review.published_at = _utc_now()
    review.published_by_user_id = user.id
    _record_incident_event(
        db,
        incident_id=incident.id,
        actor_user_id=user.id,
        event_type=IncidentEventType.POSTMORTEM_PUBLISHED,
        summary="Post-Incident Review published",
    )
    db.commit()
    db.refresh(review)
    return _require_pir_response(review)


def add_pir_action_item(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
    payload: PostIncidentActionCreateRequest,
) -> PostIncidentReviewResponse:
    incident, _ = _get_authorized_incident(db, user=user, incident_id=incident_id)
    review = db.scalar(
        select(PostIncidentReview)
        .options(selectinload(PostIncidentReview.actions).selectinload(PostIncidentActionItem.owner))
        .where(PostIncidentReview.incident_id == incident.id)
    )
    if review is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PIR not found.")
    _validate_internal_assignee(db, payload.owner_user_id)
    db.add(
        PostIncidentActionItem(
            review_id=review.id,
            title=payload.title.strip(),
            description=payload.description,
            owner_user_id=payload.owner_user_id,
            target_date=payload.target_date,
        )
    )
    db.commit()
    review = db.scalar(
        select(PostIncidentReview)
        .options(selectinload(PostIncidentReview.actions).selectinload(PostIncidentActionItem.owner))
        .where(PostIncidentReview.id == review.id)
    )
    return _require_pir_response(review)


def update_pir_action_item(
    db: Session,
    *,
    user: User,
    incident_id: uuid.UUID,
    action_id: uuid.UUID,
    payload: PostIncidentActionUpdateRequest,
) -> PostIncidentReviewResponse:
    incident, _ = _get_authorized_incident(db, user=user, incident_id=incident_id)
    review = db.scalar(
        select(PostIncidentReview)
        .options(selectinload(PostIncidentReview.actions).selectinload(PostIncidentActionItem.owner))
        .where(PostIncidentReview.incident_id == incident.id)
    )
    if review is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PIR not found.")
    action = db.scalar(
        select(PostIncidentActionItem).where(
            PostIncidentActionItem.id == action_id,
            PostIncidentActionItem.review_id == review.id,
        )
    )
    if action is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Action item not found.")
    action.status = payload.status.value
    if payload.target_date is not None:
        action.target_date = payload.target_date
    db.commit()
    review = db.scalar(
        select(PostIncidentReview)
        .options(selectinload(PostIncidentReview.actions).selectinload(PostIncidentActionItem.owner))
        .where(PostIncidentReview.id == review.id)
    )
    return _require_pir_response(review)
