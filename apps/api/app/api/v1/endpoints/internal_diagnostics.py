"""Internal support engineer endpoints for sandboxed diagnostic job orchestration (M07)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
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
from app.models.enums import AccountType
from app.schemas.agent import (
    DiagnosticCapabilityRead,
    DiagnosticJobCreateRequest,
    DiagnosticJobRead,
)
from app.security.rate_limit import enforce_authenticated_rate_limit
from app.security.tokens import hash_client_ip
from app.services.auth import AuthContext
from app.services.diagnostic_jobs import (
    cancel_diagnostic_job,
    create_diagnostic_job,
    get_diagnostic_job,
    list_diagnostic_capabilities,
    list_ticket_diagnostic_jobs,
)

router = APIRouter(prefix="/internal", tags=["Internal Diagnostics"])


def _require_internal_diagnostic_user(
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
            reason="internal_diagnostics_requires_internal_account",
            client_ip_hash=ip_hash,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )
    subject = build_authorization_subject(db, user=auth_context.user)
    if "support.diagnostics.execute" not in subject.global_permissions:
        ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
        record_authorization_denial(
            db,
            user_id=auth_context.user.id,
            session_id=auth_context.session.id,
            reason="missing_support_diagnostics_execute_permission",
            client_ip_hash=ip_hash,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )


@router.get(
    "/diagnostics/capabilities",
    response_model=list[DiagnosticCapabilityRead],
    summary="List server-registered M07 diagnostic capabilities",
)
def get_capabilities(
    request: Request,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[DiagnosticCapabilityRead]:
    _require_internal_diagnostic_user(
        request=request, auth_context=auth_context, db=db, settings=settings
    )
    return list_diagnostic_capabilities()


@router.post(
    "/tickets/{ticket_id}/diagnostic-jobs",
    response_model=DiagnosticJobRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Queue a sandboxed diagnostic job for a ticket on an enrolled agent",
)
def post_ticket_diagnostic_job(
    ticket_id: uuid.UUID,
    payload: DiagnosticJobCreateRequest,
    request: Request,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DiagnosticJobRead:
    enforce_authenticated_rate_limit(
        request,
        db,
        settings,
        route_group="diagnostic_submit",
        user_id=auth_context.user.id,
        limit=settings.rate_limit_diagnostic_requests,
        window_seconds=settings.rate_limit_diagnostic_window_seconds,
    )
    _require_internal_diagnostic_user(
        request=request, auth_context=auth_context, db=db, settings=settings
    )
    try:
        return create_diagnostic_job(
            db,
            actor=auth_context.user,
            ticket_id=ticket_id,
            payload=payload,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RoleScopeViolationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except DomainValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/tickets/{ticket_id}/diagnostic-jobs",
    response_model=list[DiagnosticJobRead],
    summary="List diagnostic jobs for an authorized internal ticket",
)
def get_ticket_diagnostic_jobs(
    ticket_id: uuid.UUID,
    request: Request,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[DiagnosticJobRead]:
    _require_internal_diagnostic_user(
        request=request, auth_context=auth_context, db=db, settings=settings
    )
    try:
        return list_ticket_diagnostic_jobs(db, actor=auth_context.user, ticket_id=ticket_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RoleScopeViolationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get(
    "/diagnostic-jobs/{job_id}",
    response_model=DiagnosticJobRead,
    summary="Inspect a single diagnostic job and its sanitized result",
)
def get_single_diagnostic_job(
    job_id: uuid.UUID,
    request: Request,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DiagnosticJobRead:
    _require_internal_diagnostic_user(
        request=request, auth_context=auth_context, db=db, settings=settings
    )
    try:
        return get_diagnostic_job(db, actor=auth_context.user, job_id=job_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RoleScopeViolationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post(
    "/diagnostic-jobs/{job_id}/cancel",
    response_model=DiagnosticJobRead,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Cancel a queued or running diagnostic job",
)
def post_cancel_diagnostic_job(
    job_id: uuid.UUID,
    request: Request,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DiagnosticJobRead:
    _require_internal_diagnostic_user(
        request=request, auth_context=auth_context, db=db, settings=settings
    )
    try:
        return cancel_diagnostic_job(db, actor=auth_context.user, job_id=job_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RoleScopeViolationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except DomainValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
