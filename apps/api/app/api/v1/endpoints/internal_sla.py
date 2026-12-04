"""Internal endpoints for SLA policies, business calendars, ticket SLA, and escalations."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies import (
    extract_client_ip,
    get_app_settings,
    get_db,
    require_csrf_for_session,
)
from app.authorization.constants import PermissionMatchMode
from app.authorization.dependencies import require_authenticated_user
from app.authorization.service import build_authorization_subject, record_authorization_denial
from app.core.config import Settings
from app.core.domain_errors import DomainValidationError, NotFoundError, RoleScopeViolationError
from app.models.enums import AccountType, EscalationStatus
from app.schemas.sla import (
    BusinessCalendarCreateRequest,
    BusinessCalendarRead,
    BusinessCalendarUpdateRequest,
    EscalationActionRequest,
    EscalationPolicyCreateRequest,
    EscalationPolicyRead,
    OrganizationSlaSummaryRead,
    SlaEvaluateResponse,
    SlaPolicyCreateRequest,
    SlaPolicyRead,
    SlaPolicyUpdateRequest,
    TicketEscalationRead,
    TicketSlaEventRead,
    TicketSlaRead,
)
from app.security.tokens import hash_client_ip
from app.services.auth import AuthContext
from app.services.internal_ticket import resolve_ticket_in_authorized_scope
from app.services.sla_admin import (
    acknowledge_escalation,
    create_business_calendar,
    create_escalation_policy,
    create_sla_policy,
    get_organization_sla_summary,
    get_ticket_sla_detail,
    list_authorized_escalations,
    list_business_calendars,
    list_escalation_policies,
    list_sla_policies,
    list_ticket_sla_events,
    resolve_escalation,
    trigger_ticket_sla_recalculation,
    update_business_calendar,
    update_sla_policy,
)
from app.services.sla_engine import evaluate_sla_and_escalations_batch
from app.tenancy.dependencies import require_tenant_context
from app.tenancy.models import TenantContext

router = APIRouter(prefix="/internal", tags=["Internal SLA & Escalations"])


def _require_internal_sla_permission(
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
            reason="internal_sla_requires_internal_account",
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


def _require_internal_tenant(
    request: Request,
    tenant_context: TenantContext,
    permission: str,
    db: Session,
    settings: Settings,
) -> None:
    if tenant_context.actor_account_type != AccountType.INTERNAL:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )
    if permission not in tenant_context.permissions:
        ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
        record_authorization_denial(
            db,
            user_id=tenant_context.actor_user_id,
            session_id=None,
            reason=f"missing_tenant_{permission}",
            client_ip_hash=ip_hash,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )


@router.get(
    "/organizations/{organization_id}/sla/calendars",
    response_model=list[BusinessCalendarRead],
)
def get_org_calendars(
    request: Request,
    tenant_context: TenantContext = Depends(
        require_tenant_context(
            "organization_id",
        )
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[BusinessCalendarRead]:
    _require_internal_tenant(request, tenant_context, "support.sla.read", db, settings)
    return list_business_calendars(db, tenant_context=tenant_context)


@router.post(
    "/organizations/{organization_id}/sla/calendars",
    response_model=BusinessCalendarRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_org_calendar(
    payload: BusinessCalendarCreateRequest,
    request: Request,
    tenant_context: TenantContext = Depends(require_tenant_context("organization_id")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> BusinessCalendarRead:
    _require_internal_tenant(request, tenant_context, "support.sla.manage", db, settings)
    try:
        return create_business_calendar(db, tenant_context=tenant_context, payload=payload)
    except DomainValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.patch(
    "/organizations/{organization_id}/sla/calendars/{calendar_id}",
    response_model=BusinessCalendarRead,
    dependencies=[Depends(require_csrf_for_session)],
)
def patch_org_calendar(
    calendar_id: uuid.UUID,
    payload: BusinessCalendarUpdateRequest,
    request: Request,
    tenant_context: TenantContext = Depends(require_tenant_context("organization_id")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> BusinessCalendarRead:
    _require_internal_tenant(request, tenant_context, "support.sla.manage", db, settings)
    try:
        return update_business_calendar(
            db, tenant_context=tenant_context, calendar_id=calendar_id, payload=payload
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DomainValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/organizations/{organization_id}/sla/escalation-policies",
    response_model=list[EscalationPolicyRead],
)
def get_org_escalation_policies(
    request: Request,
    tenant_context: TenantContext = Depends(require_tenant_context("organization_id")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[EscalationPolicyRead]:
    _require_internal_tenant(request, tenant_context, "support.sla.read", db, settings)
    return list_escalation_policies(db, tenant_context=tenant_context)


@router.post(
    "/organizations/{organization_id}/sla/escalation-policies",
    response_model=EscalationPolicyRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_org_escalation_policy(
    payload: EscalationPolicyCreateRequest,
    request: Request,
    tenant_context: TenantContext = Depends(require_tenant_context("organization_id")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EscalationPolicyRead:
    _require_internal_tenant(request, tenant_context, "support.sla.manage", db, settings)
    try:
        return create_escalation_policy(db, tenant_context=tenant_context, payload=payload)
    except DomainValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/organizations/{organization_id}/sla/policies",
    response_model=list[SlaPolicyRead],
)
def get_org_sla_policies(
    request: Request,
    tenant_context: TenantContext = Depends(require_tenant_context("organization_id")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[SlaPolicyRead]:
    _require_internal_tenant(request, tenant_context, "support.sla.read", db, settings)
    return list_sla_policies(db, tenant_context=tenant_context)


@router.post(
    "/organizations/{organization_id}/sla/policies",
    response_model=SlaPolicyRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_org_sla_policy(
    payload: SlaPolicyCreateRequest,
    request: Request,
    tenant_context: TenantContext = Depends(require_tenant_context("organization_id")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> SlaPolicyRead:
    _require_internal_tenant(request, tenant_context, "support.sla.manage", db, settings)
    try:
        return create_sla_policy(db, tenant_context=tenant_context, payload=payload)
    except DomainValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.patch(
    "/organizations/{organization_id}/sla/policies/{policy_id}",
    response_model=SlaPolicyRead,
    dependencies=[Depends(require_csrf_for_session)],
)
def patch_org_sla_policy(
    policy_id: uuid.UUID,
    payload: SlaPolicyUpdateRequest,
    request: Request,
    tenant_context: TenantContext = Depends(require_tenant_context("organization_id")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> SlaPolicyRead:
    _require_internal_tenant(request, tenant_context, "support.sla.manage", db, settings)
    try:
        return update_sla_policy(
            db, tenant_context=tenant_context, policy_id=policy_id, payload=payload
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DomainValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/organizations/{organization_id}/sla/summary",
    response_model=OrganizationSlaSummaryRead,
)
def get_org_sla_summary(
    request: Request,
    tenant_context: TenantContext = Depends(require_tenant_context("organization_id")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> OrganizationSlaSummaryRead:
    _require_internal_tenant(request, tenant_context, "support.sla.read", db, settings)
    return get_organization_sla_summary(db, tenant_context=tenant_context)


@router.get(
    "/tickets/{ticket_id}/sla",
    response_model=TicketSlaRead,
)
def get_ticket_sla(
    ticket_id: uuid.UUID,
    request: Request,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> TicketSlaRead:
    _require_internal_sla_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.sla.read",
    )
    try:
        tenant_ctx, ticket = resolve_ticket_in_authorized_scope(
            db, user=auth_context.user, ticket_id=ticket_id
        )
        return get_ticket_sla_detail(
            db, ticket_id=ticket.id, organization_id=tenant_ctx.organization_id
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RoleScopeViolationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get(
    "/tickets/{ticket_id}/sla/events",
    response_model=list[TicketSlaEventRead],
)
def get_ticket_sla_history(
    ticket_id: uuid.UUID,
    request: Request,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[TicketSlaEventRead]:
    _require_internal_sla_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.sla.read",
    )
    try:
        tenant_ctx, ticket = resolve_ticket_in_authorized_scope(
            db, user=auth_context.user, ticket_id=ticket_id
        )
        return list_ticket_sla_events(
            db, ticket_id=ticket.id, organization_id=tenant_ctx.organization_id
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RoleScopeViolationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post(
    "/tickets/{ticket_id}/sla/recalculate",
    response_model=TicketSlaRead,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_ticket_sla_recalculate(
    ticket_id: uuid.UUID,
    request: Request,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> TicketSlaRead:
    _require_internal_sla_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.sla.manage",
    )
    try:
        _, ticket = resolve_ticket_in_authorized_scope(
            db, user=auth_context.user, ticket_id=ticket_id
        )
        return trigger_ticket_sla_recalculation(
            db, ticket=ticket, actor_user_id=auth_context.user.id
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RoleScopeViolationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get(
    "/escalations",
    response_model=list[TicketEscalationRead],
)
def get_escalations(
    request: Request,
    status_filter: EscalationStatus | None = Query(default=None, alias="status"),
    ticket_id: uuid.UUID | None = Query(default=None),
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[TicketEscalationRead]:
    _require_internal_sla_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.sla.read",
    )
    try:
        return list_authorized_escalations(
            db, actor=auth_context.user, status_filter=status_filter, ticket_id=ticket_id
        )
    except RoleScopeViolationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post(
    "/escalations/{escalation_id}/acknowledge",
    response_model=TicketEscalationRead,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_acknowledge_escalation(
    escalation_id: uuid.UUID,
    request: Request,
    payload: EscalationActionRequest | None = None,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> TicketEscalationRead:
    _require_internal_sla_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.sla.manage",
    )
    try:
        return acknowledge_escalation(
            db,
            actor=auth_context.user,
            escalation_id=escalation_id,
            notes=payload.notes if payload else None,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RoleScopeViolationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except DomainValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/escalations/{escalation_id}/resolve",
    response_model=TicketEscalationRead,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_resolve_escalation(
    escalation_id: uuid.UUID,
    request: Request,
    payload: EscalationActionRequest | None = None,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> TicketEscalationRead:
    _require_internal_sla_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.sla.manage",
    )
    try:
        return resolve_escalation(
            db,
            actor=auth_context.user,
            escalation_id=escalation_id,
            notes=payload.notes if payload else None,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RoleScopeViolationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except DomainValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/sla/evaluate",
    response_model=SlaEvaluateResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_evaluate_sla_batch(
    request: Request,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> SlaEvaluateResponse:
    _require_internal_sla_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.sla.manage",
    )
    stats = evaluate_sla_and_escalations_batch(db)
    return SlaEvaluateResponse(**stats)


# Keep unused import referenced if needed
_ = PermissionMatchMode.ANY
