"""Internal and customer-facing endpoints for M09 Incident, Problem, and PIR management."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import (
    extract_client_ip,
    get_app_settings,
    get_db,
    require_csrf_for_session,
)
from app.authorization.dependencies import require_authenticated_user
from app.authorization.service import build_authorization_subject, record_authorization_denial
from app.core.config import Settings
from app.models.enums import AccountType, IncidentSeverity, IncidentStatus, ProblemStatus
from app.schemas.incident import (
    IncidentAssignRequest,
    IncidentCreateRequest,
    IncidentCustomerUpdatePublishRequest,
    IncidentCustomerUpdateResponse,
    IncidentDetailResponse,
    IncidentEvidenceLinkRequest,
    IncidentNoteCreateRequest,
    IncidentOrganizationAddRequest,
    IncidentSeverityChangeRequest,
    IncidentSummaryResponse,
    IncidentTicketLinkRequest,
    IncidentTicketUnlinkRequest,
    IncidentTransitionRequest,
    IncidentUpdateRequest,
    PostIncidentActionCreateRequest,
    PostIncidentActionUpdateRequest,
    PostIncidentReviewDecisionRequest,
    PostIncidentReviewResponse,
    PostIncidentReviewUpsertRequest,
    ProblemCreateRequest,
    ProblemDetailResponse,
    ProblemEvidenceLinkRequest,
    ProblemIncidentLinkRequest,
    ProblemSummaryResponse,
    ProblemTicketLinkRequest,
    ProblemTransitionRequest,
    ProblemUpdateRequest,
)
from app.security.tokens import hash_client_ip
from app.services.auth import AuthContext
from app.services.incident import (
    add_incident_internal_note,
    add_incident_organization,
    add_pir_action_item,
    assign_incident,
    change_incident_severity,
    create_incident,
    create_problem,
    get_incident_detail,
    get_problem_detail,
    link_evidence_to_incident,
    link_evidence_to_problem,
    link_incident_to_problem,
    link_ticket_to_incident,
    link_ticket_to_problem,
    list_customer_incident_updates,
    list_incidents,
    list_problems,
    publish_incident_customer_update,
    publish_post_incident_review,
    review_post_incident_review,
    submit_post_incident_review,
    transition_incident,
    transition_problem,
    unlink_ticket_from_incident,
    update_incident,
    update_pir_action_item,
    update_problem,
    upsert_post_incident_review,
)
from app.tenancy.dependencies import require_tenant_permission
from app.tenancy.models import TenantContext

router = APIRouter(prefix="/internal", tags=["Internal Incidents & Problems"])
customer_router = APIRouter(
    prefix="/organizations/{organization_id}/incidents",
    tags=["Customer Incidents"],
)


def _require_internal_permission(
    *,
    request: Request,
    auth_context: AuthContext,
    db: Session,
    settings: Settings,
    permission: str,
) -> None:
    if auth_context.user.account_type != AccountType.INTERNAL.value:
        ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
        record_authorization_denial(
            db,
            user_id=auth_context.user.id,
            session_id=auth_context.session.id,
            reason="internal_incident_requires_internal_account",
            client_ip_hash=ip_hash,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )
    subject = build_authorization_subject(db, user=auth_context.user)
    if permission not in subject.global_permissions:
        ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
        record_authorization_denial(
            db,
            user_id=auth_context.user.id,
            session_id=auth_context.session.id,
            reason=f"missing_{permission}",
            client_ip_hash=ip_hash,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )


# ---------------------------------------------------------------------------
# Internal Incident Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/incidents",
    response_model=list[IncidentSummaryResponse],
    status_code=status.HTTP_200_OK,
)
def get_internal_incidents(
    request: Request,
    response: Response,
    status_filter: IncidentStatus | None = Query(default=None, alias="status"),
    severity_filter: IncidentSeverity | None = Query(default=None, alias="severity"),
    organization_id: uuid.UUID | None = Query(default=None),
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[IncidentSummaryResponse]:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.read",
    )
    return list_incidents(
        db,
        user=auth_context.user,
        status_filter=status_filter,
        severity_filter=severity_filter,
        organization_id=organization_id,
    )


@router.post(
    "/incidents",
    response_model=IncidentDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_incident(
    payload: IncidentCreateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> IncidentDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.manage",
    )
    return create_incident(db, user=auth_context.user, payload=payload)


@router.get(
    "/incidents/{incident_id}",
    response_model=IncidentDetailResponse,
    status_code=status.HTTP_200_OK,
)
def get_internal_incident_detail(
    incident_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> IncidentDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.read",
    )
    return get_incident_detail(db, user=auth_context.user, incident_id=incident_id)


@router.patch(
    "/incidents/{incident_id}",
    response_model=IncidentDetailResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def patch_internal_incident(
    incident_id: uuid.UUID,
    payload: IncidentUpdateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> IncidentDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.manage",
    )
    return update_incident(db, user=auth_context.user, incident_id=incident_id, payload=payload)


@router.post(
    "/incidents/{incident_id}/transition",
    response_model=IncidentDetailResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_incident_transition(
    incident_id: uuid.UUID,
    payload: IncidentTransitionRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> IncidentDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.manage",
    )
    return transition_incident(
        db, user=auth_context.user, incident_id=incident_id, payload=payload
    )


@router.post(
    "/incidents/{incident_id}/severity",
    response_model=IncidentDetailResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_incident_severity(
    incident_id: uuid.UUID,
    payload: IncidentSeverityChangeRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> IncidentDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.manage",
    )
    return change_incident_severity(
        db, user=auth_context.user, incident_id=incident_id, payload=payload
    )


@router.post(
    "/incidents/{incident_id}/assign",
    response_model=IncidentDetailResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_incident_assign(
    incident_id: uuid.UUID,
    payload: IncidentAssignRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> IncidentDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.manage",
    )
    return assign_incident(db, user=auth_context.user, incident_id=incident_id, payload=payload)


@router.post(
    "/incidents/{incident_id}/organizations",
    response_model=IncidentDetailResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_incident_organization(
    incident_id: uuid.UUID,
    payload: IncidentOrganizationAddRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> IncidentDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.manage",
    )
    return add_incident_organization(
        db,
        user=auth_context.user,
        incident_id=incident_id,
        organization_id=payload.organization_id,
    )


@router.post(
    "/incidents/{incident_id}/tickets",
    response_model=IncidentDetailResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_incident_ticket_link(
    incident_id: uuid.UUID,
    payload: IncidentTicketLinkRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> IncidentDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.manage",
    )
    return link_ticket_to_incident(
        db, user=auth_context.user, incident_id=incident_id, ticket_id=payload.ticket_id
    )


@router.post(
    "/incidents/{incident_id}/tickets/{ticket_id}/unlink",
    response_model=IncidentDetailResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_incident_ticket_unlink(
    incident_id: uuid.UUID,
    ticket_id: uuid.UUID,
    payload: IncidentTicketUnlinkRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> IncidentDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.manage",
    )
    return unlink_ticket_from_incident(
        db,
        user=auth_context.user,
        incident_id=incident_id,
        ticket_id=ticket_id,
        reason=payload.reason,
    )


@router.post(
    "/incidents/{incident_id}/evidence",
    response_model=IncidentDetailResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_incident_evidence_link(
    incident_id: uuid.UUID,
    payload: IncidentEvidenceLinkRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> IncidentDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.manage",
    )
    return link_evidence_to_incident(
        db, user=auth_context.user, incident_id=incident_id, evidence_id=payload.evidence_id
    )


@router.post(
    "/incidents/{incident_id}/notes",
    response_model=IncidentDetailResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_incident_note(
    incident_id: uuid.UUID,
    payload: IncidentNoteCreateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> IncidentDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.manage",
    )
    return add_incident_internal_note(
        db, user=auth_context.user, incident_id=incident_id, payload=payload
    )


@router.post(
    "/incidents/{incident_id}/customer-updates",
    response_model=IncidentDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_incident_customer_update(
    incident_id: uuid.UUID,
    payload: IncidentCustomerUpdatePublishRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> IncidentDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.publish",
    )
    return publish_incident_customer_update(
        db, user=auth_context.user, incident_id=incident_id, payload=payload
    )


# ---------------------------------------------------------------------------
# Post-Incident Review (PIR) Endpoints
# ---------------------------------------------------------------------------


@router.put(
    "/incidents/{incident_id}/postmortem",
    response_model=PostIncidentReviewResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def put_internal_incident_pir(
    incident_id: uuid.UUID,
    payload: PostIncidentReviewUpsertRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PostIncidentReviewResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.manage",
    )
    return upsert_post_incident_review(
        db, user=auth_context.user, incident_id=incident_id, payload=payload
    )


@router.post(
    "/incidents/{incident_id}/postmortem/submit",
    response_model=PostIncidentReviewResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_incident_pir_submit(
    incident_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PostIncidentReviewResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.manage",
    )
    return submit_post_incident_review(db, user=auth_context.user, incident_id=incident_id)


@router.post(
    "/incidents/{incident_id}/postmortem/review",
    response_model=PostIncidentReviewResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_incident_pir_review(
    incident_id: uuid.UUID,
    payload: PostIncidentReviewDecisionRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PostIncidentReviewResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.postmortems.review",
    )
    return review_post_incident_review(
        db, user=auth_context.user, incident_id=incident_id, payload=payload
    )


@router.post(
    "/incidents/{incident_id}/postmortem/publish",
    response_model=PostIncidentReviewResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_incident_pir_publish(
    incident_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PostIncidentReviewResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.postmortems.publish",
    )
    return publish_post_incident_review(db, user=auth_context.user, incident_id=incident_id)


@router.post(
    "/incidents/{incident_id}/postmortem/actions",
    response_model=PostIncidentReviewResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_incident_pir_action(
    incident_id: uuid.UUID,
    payload: PostIncidentActionCreateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PostIncidentReviewResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.manage",
    )
    return add_pir_action_item(db, user=auth_context.user, incident_id=incident_id, payload=payload)


@router.patch(
    "/incidents/{incident_id}/postmortem/actions/{action_id}",
    response_model=PostIncidentReviewResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def patch_internal_incident_pir_action(
    incident_id: uuid.UUID,
    action_id: uuid.UUID,
    payload: PostIncidentActionUpdateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PostIncidentReviewResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.incidents.manage",
    )
    return update_pir_action_item(
        db,
        user=auth_context.user,
        incident_id=incident_id,
        action_id=action_id,
        payload=payload,
    )


# ---------------------------------------------------------------------------
# Internal Problem Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/problems",
    response_model=list[ProblemSummaryResponse],
    status_code=status.HTTP_200_OK,
)
def get_internal_problems(
    request: Request,
    response: Response,
    status_filter: ProblemStatus | None = Query(default=None, alias="status"),
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[ProblemSummaryResponse]:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.problems.read",
    )
    return list_problems(db, user=auth_context.user, status_filter=status_filter)


@router.post(
    "/problems",
    response_model=ProblemDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_problem(
    payload: ProblemCreateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ProblemDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.problems.manage",
    )
    return create_problem(db, user=auth_context.user, payload=payload)


@router.get(
    "/problems/{problem_id}",
    response_model=ProblemDetailResponse,
    status_code=status.HTTP_200_OK,
)
def get_internal_problem_detail(
    problem_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ProblemDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.problems.read",
    )
    return get_problem_detail(db, user=auth_context.user, problem_id=problem_id)


@router.patch(
    "/problems/{problem_id}",
    response_model=ProblemDetailResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def patch_internal_problem(
    problem_id: uuid.UUID,
    payload: ProblemUpdateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ProblemDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.problems.manage",
    )
    return update_problem(db, user=auth_context.user, problem_id=problem_id, payload=payload)


@router.post(
    "/problems/{problem_id}/transition",
    response_model=ProblemDetailResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_problem_transition(
    problem_id: uuid.UUID,
    payload: ProblemTransitionRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ProblemDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.problems.manage",
    )
    return transition_problem(db, user=auth_context.user, problem_id=problem_id, payload=payload)


@router.post(
    "/problems/{problem_id}/incidents",
    response_model=ProblemDetailResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_problem_incident_link(
    problem_id: uuid.UUID,
    payload: ProblemIncidentLinkRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ProblemDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.problems.manage",
    )
    return link_incident_to_problem(
        db, user=auth_context.user, problem_id=problem_id, incident_id=payload.incident_id
    )


@router.post(
    "/problems/{problem_id}/tickets",
    response_model=ProblemDetailResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_problem_ticket_link(
    problem_id: uuid.UUID,
    payload: ProblemTicketLinkRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ProblemDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.problems.manage",
    )
    return link_ticket_to_problem(
        db, user=auth_context.user, problem_id=problem_id, ticket_id=payload.ticket_id
    )


@router.post(
    "/problems/{problem_id}/evidence",
    response_model=ProblemDetailResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_problem_evidence_link(
    problem_id: uuid.UUID,
    payload: ProblemEvidenceLinkRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ProblemDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.problems.manage",
    )
    return link_evidence_to_problem(
        db, user=auth_context.user, problem_id=problem_id, evidence_id=payload.evidence_id
    )


# ---------------------------------------------------------------------------
# Customer Incident Announcements (Strictly Tenant-Scoped)
# ---------------------------------------------------------------------------


@customer_router.get(
    "",
    response_model=list[IncidentCustomerUpdateResponse],
    status_code=status.HTTP_200_OK,
)
def get_customer_incident_updates(
    response: Response,
    tenant_context: TenantContext = Depends(require_tenant_permission("customer.tickets.read")),
    db: Session = Depends(get_db),
) -> list[IncidentCustomerUpdateResponse]:
    """Return customer-visible incident announcements for the verified organization only."""
    response.headers["Cache-Control"] = "no-store"
    return list_customer_incident_updates(db, tenant_context=tenant_context)
