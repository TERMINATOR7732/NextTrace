"""Internal support engineering ticket management endpoints."""

import uuid
from datetime import datetime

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
from app.core.domain_errors import DomainValidationError, NotFoundError, RoleScopeViolationError
from app.models.enums import (
    AccountType,
    EvidenceCategory,
    EvidenceClassification,
    TicketPriority,
    TicketStatus,
    WorkbenchView,
)
from app.schemas.evidence import (
    EvidenceCreateRequest,
    EvidenceListResponse,
    EvidenceRead,
    EvidenceUpdateRequest,
    TimelineListResponse,
)
from app.schemas.internal_ticket import (
    InternalAssigneeSummary,
    InternalTicketActivityListResponse,
    InternalTicketAssignmentRequest,
    InternalTicketDetail,
    InternalTicketListResponse,
    InternalTicketMessageCreateRequest,
    InternalTicketMessageRead,
    InternalTicketPriorityRequest,
    InternalTicketStatusRequest,
    InternalWorkbenchSummaryResponse,
)
from app.security.tokens import hash_client_ip
from app.services.auth import AuthContext
from app.services.evidence import (
    create_ticket_evidence,
    get_ticket_evidence_detail,
    get_unified_investigation_timeline,
    list_ticket_evidence,
    update_ticket_evidence,
)
from app.services.internal_ticket import (
    add_internal_ticket_message,
    assign_internal_ticket,
    get_internal_ticket_detail,
    get_internal_workbench_summary,
    list_eligible_assignees,
    list_internal_ticket_activity,
    list_internal_tickets,
    resolve_ticket_in_authorized_scope,
    transition_internal_ticket_status,
    update_internal_ticket_priority,
)
from app.tenancy.context import bind_tenant_context

router = APIRouter(prefix="/internal", tags=["Internal Support Tickets"])


def _require_internal_permission(
    permission: str,
    *,
    request: Request,
    auth_context: AuthContext,
    db: Session,
    settings: Settings,
) -> None:
    if auth_context.user.account_type != AccountType.INTERNAL.value:
        ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
        record_authorization_denial(
            db,
            user_id=auth_context.user.id,
            session_id=auth_context.session.id,
            reason="internal_surface_requires_internal_account",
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
            reason=f"missing_internal_permission:{permission}",
            client_ip_hash=ip_hash,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )


def _record_scope_denial(
    db: Session,
    *,
    request: Request,
    auth_context: AuthContext,
    settings: Settings,
    reason: str,
) -> HTTPException:
    ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
    record_authorization_denial(
        db,
        user_id=auth_context.user.id,
        session_id=auth_context.session.id,
        reason=reason,
        client_ip_hash=ip_hash,
    )
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Insufficient permissions",
    )


@router.get(
    "/assignees",
    response_model=list[InternalAssigneeSummary],
    status_code=status.HTTP_200_OK,
    summary="List active internal support personnel eligible for ticket assignment",
)
def get_assignees(
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[InternalAssigneeSummary]:
    """Return active internal engineers/managers without exposing private emails."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.manage",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    return list_eligible_assignees(db)


@router.get(
    "/workbench/summary",
    response_model=InternalWorkbenchSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get server-computed PSE workbench queue counts",
)
def get_workbench_summary(
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> InternalWorkbenchSummaryResponse:
    """Return bounded queue counts strictly within active support grants."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    return get_internal_workbench_summary(db, user=auth_context.user)


@router.get(
    "/tickets",
    response_model=InternalTicketListResponse,
    status_code=status.HTTP_200_OK,
    summary="List support tickets within the internal user's authorized support scope",
)
def get_internal_ticket_queue(
    request: Request,
    response: Response,
    view: WorkbenchView | None = Query(default=None),
    organization_id: uuid.UUID | None = Query(default=None),
    status_filter: TicketStatus | None = Query(default=None, alias="status"),
    priority_filter: TicketPriority | None = Query(default=None, alias="priority"),
    assigned_engineer_user_id: uuid.UUID | None = Query(default=None),
    unassigned_only: bool = Query(default=False),
    product_service: str | None = Query(default=None, max_length=120),
    updated_since: datetime | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> InternalTicketListResponse:
    """Return paginated tickets strictly filtered by active OrganizationSupportGrants."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        return list_internal_tickets(
            db,
            user=auth_context.user,
            view=view,
            organization_id=organization_id,
            status_filter=status_filter,
            priority_filter=priority_filter,
            assigned_engineer_user_id=assigned_engineer_user_id,
            unassigned_only=unassigned_only,
            product_service=product_service,
            updated_since=updated_since,
            search=search,
            limit=limit,
            offset=offset,
        )
    except RoleScopeViolationError as exc:
        raise _record_scope_denial(
            db,
            request=request,
            auth_context=auth_context,
            settings=settings,
            reason="internal_queue_org_scope_denied",
        ) from exc


@router.get(
    "/tickets/{ticket_id}",
    response_model=InternalTicketDetail,
    status_code=status.HTTP_200_OK,
    summary="Get internal ticket workspace detail",
)
def get_internal_ticket(
    ticket_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> InternalTicketDetail:
    """Fetch internal ticket detail if the ticket belongs to an authorized support org."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        tenant_ctx, ticket = resolve_ticket_in_authorized_scope(
            db,
            user=auth_context.user,
            ticket_id=ticket_id,
        )
        try:
            return get_internal_ticket_detail(db, tenant_context=tenant_ctx, ticket=ticket)
        finally:
            bind_tenant_context(None)
    except RoleScopeViolationError as exc:
        raise _record_scope_denial(
            db,
            request=request,
            auth_context=auth_context,
            settings=settings,
            reason="internal_ticket_no_support_grant",
        ) from exc
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        ) from exc


@router.patch(
    "/tickets/{ticket_id}/assignment",
    response_model=InternalTicketDetail,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Assign or unassign an active internal support engineer",
)
def patch_ticket_assignment(
    ticket_id: uuid.UUID,
    payload: InternalTicketAssignmentRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> InternalTicketDetail:
    """Assign a ticket to an active internal support engineer."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.manage",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        tenant_ctx, ticket = resolve_ticket_in_authorized_scope(
            db,
            user=auth_context.user,
            ticket_id=ticket_id,
        )
        try:
            return assign_internal_ticket(
                db,
                tenant_context=tenant_ctx,
                ticket=ticket,
                assigned_engineer_user_id=payload.assigned_engineer_user_id,
            )
        finally:
            bind_tenant_context(None)
    except RoleScopeViolationError as exc:
        raise _record_scope_denial(
            db,
            request=request,
            auth_context=auth_context,
            settings=settings,
            reason="internal_ticket_assignment_denied",
        ) from exc
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        ) from exc
    except DomainValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.patch(
    "/tickets/{ticket_id}/status",
    response_model=InternalTicketDetail,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Transition ticket workflow status",
)
def patch_ticket_status(
    ticket_id: uuid.UUID,
    payload: InternalTicketStatusRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> InternalTicketDetail:
    """Validate and apply an explicit ticket status transition."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.manage",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        tenant_ctx, ticket = resolve_ticket_in_authorized_scope(
            db,
            user=auth_context.user,
            ticket_id=ticket_id,
        )
        try:
            return transition_internal_ticket_status(
                db,
                tenant_context=tenant_ctx,
                ticket=ticket,
                new_status=payload.status,
            )
        finally:
            bind_tenant_context(None)
    except RoleScopeViolationError as exc:
        raise _record_scope_denial(
            db,
            request=request,
            auth_context=auth_context,
            settings=settings,
            reason="internal_ticket_status_policy_denied",
        ) from exc
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        ) from exc
    except DomainValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.patch(
    "/tickets/{ticket_id}/priority",
    response_model=InternalTicketDetail,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Update internal ticket priority",
)
def patch_ticket_priority(
    ticket_id: uuid.UUID,
    payload: InternalTicketPriorityRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> InternalTicketDetail:
    """Update ticket priority within authorized support scope."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.manage",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        tenant_ctx, ticket = resolve_ticket_in_authorized_scope(
            db,
            user=auth_context.user,
            ticket_id=ticket_id,
        )
        try:
            return update_internal_ticket_priority(
                db,
                tenant_context=tenant_ctx,
                ticket=ticket,
                new_priority=payload.priority,
            )
        finally:
            bind_tenant_context(None)
    except RoleScopeViolationError as exc:
        raise _record_scope_denial(
            db,
            request=request,
            auth_context=auth_context,
            settings=settings,
            reason="internal_ticket_priority_denied",
        ) from exc
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        ) from exc
    except DomainValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post(
    "/tickets/{ticket_id}/messages",
    response_model=InternalTicketMessageRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Add an internal note or customer-visible reply to a ticket",
)
def post_ticket_message(
    ticket_id: uuid.UUID,
    payload: InternalTicketMessageCreateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> InternalTicketMessageRead:
    """Create a visibility-enforced ticket message."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.manage",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        tenant_ctx, ticket = resolve_ticket_in_authorized_scope(
            db,
            user=auth_context.user,
            ticket_id=ticket_id,
        )
        try:
            return add_internal_ticket_message(
                db,
                tenant_context=tenant_ctx,
                ticket=ticket,
                payload=payload,
            )
        finally:
            bind_tenant_context(None)
    except RoleScopeViolationError as exc:
        raise _record_scope_denial(
            db,
            request=request,
            auth_context=auth_context,
            settings=settings,
            reason="internal_ticket_message_denied",
        ) from exc
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        ) from exc


@router.get(
    "/tickets/{ticket_id}/activity",
    response_model=InternalTicketActivityListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get authorized ticket activity timeline",
)
def get_ticket_activity(
    ticket_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> InternalTicketActivityListResponse:
    """Return append-only activity timeline events visible to the internal user."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        tenant_ctx, ticket = resolve_ticket_in_authorized_scope(
            db,
            user=auth_context.user,
            ticket_id=ticket_id,
        )
        try:
            return list_internal_ticket_activity(
                db,
                tenant_context=tenant_ctx,
                ticket=ticket,
            )
        finally:
            bind_tenant_context(None)
    except RoleScopeViolationError as exc:
        raise _record_scope_denial(
            db,
            request=request,
            auth_context=auth_context,
            settings=settings,
            reason="internal_ticket_activity_denied",
        ) from exc
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        ) from exc


@router.get(
    "/tickets/{ticket_id}/evidence",
    response_model=EvidenceListResponse,
    status_code=status.HTTP_200_OK,
    summary="List internal investigation evidence for an authorized ticket",
)
def get_ticket_evidence_list(
    ticket_id: uuid.UUID,
    request: Request,
    response: Response,
    category: EvidenceCategory | None = Query(default=None),
    classification: EvidenceClassification | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EvidenceListResponse:
    """List internal-only investigation evidence records."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    _require_internal_permission(
        "support.internal_notes.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        tenant_ctx, ticket = resolve_ticket_in_authorized_scope(
            db,
            user=auth_context.user,
            ticket_id=ticket_id,
        )
        try:
            return list_ticket_evidence(
                db,
                tenant_context=tenant_ctx,
                ticket=ticket,
                category=category,
                classification=classification,
                limit=limit,
                offset=offset,
            )
        finally:
            bind_tenant_context(None)
    except RoleScopeViolationError as exc:
        raise _record_scope_denial(
            db,
            request=request,
            auth_context=auth_context,
            settings=settings,
            reason="internal_ticket_evidence_denied",
        ) from exc
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        ) from exc


@router.post(
    "/tickets/{ticket_id}/evidence",
    response_model=EvidenceRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Record internal investigation evidence for an authorized ticket",
)
def post_ticket_evidence(
    ticket_id: uuid.UUID,
    payload: EvidenceCreateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EvidenceRead:
    """Create redacted internal-only investigation evidence and audit event."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.manage",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    _require_internal_permission(
        "support.internal_notes.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        tenant_ctx, ticket = resolve_ticket_in_authorized_scope(
            db,
            user=auth_context.user,
            ticket_id=ticket_id,
        )
        try:
            return create_ticket_evidence(
                db,
                tenant_context=tenant_ctx,
                ticket=ticket,
                payload=payload,
            )
        finally:
            bind_tenant_context(None)
    except RoleScopeViolationError as exc:
        raise _record_scope_denial(
            db,
            request=request,
            auth_context=auth_context,
            settings=settings,
            reason="internal_ticket_evidence_create_denied",
        ) from exc
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        ) from exc


@router.get(
    "/tickets/{ticket_id}/evidence/{evidence_id}",
    response_model=EvidenceRead,
    status_code=status.HTTP_200_OK,
    summary="Get a single internal investigation evidence record",
)
def get_ticket_evidence_item(
    ticket_id: uuid.UUID,
    evidence_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EvidenceRead:
    """Fetch a single internal-only evidence record scoped to ticket and org."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    _require_internal_permission(
        "support.internal_notes.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        tenant_ctx, ticket = resolve_ticket_in_authorized_scope(
            db,
            user=auth_context.user,
            ticket_id=ticket_id,
        )
        try:
            return get_ticket_evidence_detail(
                db,
                tenant_context=tenant_ctx,
                ticket=ticket,
                evidence_id=evidence_id,
            )
        finally:
            bind_tenant_context(None)
    except RoleScopeViolationError as exc:
        raise _record_scope_denial(
            db,
            request=request,
            auth_context=auth_context,
            settings=settings,
            reason="internal_ticket_evidence_get_denied",
        ) from exc
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.patch(
    "/tickets/{ticket_id}/evidence/{evidence_id}",
    response_model=EvidenceRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Update internal investigation evidence classification or content",
)
def patch_ticket_evidence_item(
    ticket_id: uuid.UUID,
    evidence_id: uuid.UUID,
    payload: EvidenceUpdateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EvidenceRead:
    """Update redacted internal-only evidence and append an audit event."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.manage",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    _require_internal_permission(
        "support.internal_notes.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        tenant_ctx, ticket = resolve_ticket_in_authorized_scope(
            db,
            user=auth_context.user,
            ticket_id=ticket_id,
        )
        try:
            return update_ticket_evidence(
                db,
                tenant_context=tenant_ctx,
                ticket=ticket,
                evidence_id=evidence_id,
                payload=payload,
            )
        finally:
            bind_tenant_context(None)
    except RoleScopeViolationError as exc:
        raise _record_scope_denial(
            db,
            request=request,
            auth_context=auth_context,
            settings=settings,
            reason="internal_ticket_evidence_patch_denied",
        ) from exc
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get(
    "/tickets/{ticket_id}/timeline",
    response_model=TimelineListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get paginated chronological investigation and audit timeline",
)
def get_ticket_timeline_endpoint(
    ticket_id: uuid.UUID,
    request: Request,
    response: Response,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> TimelineListResponse:
    """Return paginated chronological timeline events with visibility filtering."""
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    try:
        tenant_ctx, ticket = resolve_ticket_in_authorized_scope(
            db,
            user=auth_context.user,
            ticket_id=ticket_id,
        )
        try:
            return get_unified_investigation_timeline(
                db,
                tenant_context=tenant_ctx,
                ticket=ticket,
                limit=limit,
                offset=offset,
            )
        finally:
            bind_tenant_context(None)
    except RoleScopeViolationError as exc:
        raise _record_scope_denial(
            db,
            request=request,
            auth_context=auth_context,
            settings=settings,
            reason="internal_ticket_timeline_denied",
        ) from exc
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        ) from exc
