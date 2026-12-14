"""Outbound-authenticated endpoints for NextTrace Local Diagnostic Agent."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import extract_client_ip, get_app_settings, get_db
from app.core.config import Settings
from app.core.domain_errors import DomainValidationError, NotFoundError, RoleScopeViolationError
from app.models.agent import DiagnosticAgentDevice
from app.schemas.agent import (
    AgentCredentialRotateResponse,
    AgentEnrollRequest,
    AgentEnrollResponse,
    AgentHeartbeatRequest,
    AgentHeartbeatResponse,
    AgentJobEnvelope,
    AgentJobResultSubmitRequest,
    AgentJobStatusUpdateRequest,
    AgentNextJobResponse,
    DiagnosticJobRead,
)
from app.security.rate_limit import rate_limit_by_ip
from app.security.tokens import hash_client_ip
from app.services.agent import (
    authenticate_agent_bearer_token,
    enroll_agent_device,
    poll_next_agent_job,
    record_agent_heartbeat,
    rotate_agent_credential,
)
from app.services.diagnostic_jobs import (
    claim_agent_job,
    submit_agent_job_result,
    update_agent_job_status,
)

router = APIRouter(prefix="/agent", tags=["Diagnostic Agent Protocol"])


def _extract_bearer_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return None
    parts = auth_header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token if token else None


def require_authenticated_agent(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DiagnosticAgentDevice:
    """Authenticate an agent strictly via Authorization: Bearer token (never browser cookies)."""
    raw_token = _extract_bearer_token(request)
    ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
    device = authenticate_agent_bearer_token(
        db,
        raw_token=raw_token,
        client_ip_hash=ip_hash,
    )
    if device is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked diagnostic agent credential.",
        )
    return device


@router.post(
    "/enroll",
    response_model=AgentEnrollResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(
            rate_limit_by_ip(
                route_group="agent_enroll",
                limit_getter=lambda s: (
                    s.rate_limit_agent_enroll_requests,
                    s.rate_limit_agent_enroll_window_seconds,
                ),
            )
        )
    ],
    summary="Exchange a single-use pairing code for a device credential",
)
def agent_enroll(
    payload: AgentEnrollRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AgentEnrollResponse:
    """Enroll a local diagnostic agent using a single-use pairing code."""
    response.headers["Cache-Control"] = "no-store"
    client_ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
    try:
        return enroll_agent_device(db, payload=payload, client_ip_hash=client_ip_hash)
    except RoleScopeViolationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except DomainValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post(
    "/rotate-credential",
    response_model=AgentCredentialRotateResponse,
    status_code=status.HTTP_200_OK,
    summary="Rotate the authenticated diagnostic agent's Bearer credential",
)
def agent_rotate_credential(
    request: Request,
    response: Response,
    device: DiagnosticAgentDevice = Depends(require_authenticated_agent),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AgentCredentialRotateResponse:
    """Issue a new Bearer token and immediately invalidate the previous device token."""
    response.headers["Cache-Control"] = "no-store"
    client_ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
    try:
        return rotate_agent_credential(db, device=device, client_ip_hash=client_ip_hash)
    except RoleScopeViolationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc


@router.post(
    "/heartbeat",
    response_model=AgentHeartbeatResponse,
    status_code=status.HTTP_200_OK,
    summary="Report agent health, version, and declared capabilities",
)
def agent_heartbeat(
    payload: AgentHeartbeatRequest,
    response: Response,
    device: DiagnosticAgentDevice = Depends(require_authenticated_agent),
    db: Session = Depends(get_db),
) -> AgentHeartbeatResponse:
    """Record a server-clocked heartbeat for the authenticated device."""
    response.headers["Cache-Control"] = "no-store"
    return record_agent_heartbeat(db, device=device, payload=payload)


@router.get(
    "/jobs/next",
    response_model=AgentNextJobResponse,
    status_code=status.HTTP_200_OK,
    summary="Poll for the next authorized diagnostic job",
)
def agent_jobs_next(
    response: Response,
    device: DiagnosticAgentDevice = Depends(require_authenticated_agent),
    db: Session = Depends(get_db),
) -> AgentNextJobResponse:
    """Return at most one valid, non-expired, allowlisted job for the device."""
    response.headers["Cache-Control"] = "no-store"
    return poll_next_agent_job(db, device=device)


@router.post(
    "/jobs/{job_id}/claim",
    response_model=AgentJobEnvelope,
    status_code=status.HTTP_200_OK,
    summary="Atomically claim a queued diagnostic job",
)
def agent_claim_job(
    job_id: uuid.UUID,
    response: Response,
    device: DiagnosticAgentDevice = Depends(require_authenticated_agent),
    db: Session = Depends(get_db),
) -> AgentJobEnvelope:
    response.headers["Cache-Control"] = "no-store"
    try:
        return claim_agent_job(db, device=device, job_id=job_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RoleScopeViolationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except DomainValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/jobs/{job_id}/status",
    response_model=DiagnosticJobRead,
    status_code=status.HTTP_200_OK,
    summary="Report agent job validation/running progress",
)
def agent_update_job_status(
    job_id: uuid.UUID,
    payload: AgentJobStatusUpdateRequest,
    response: Response,
    device: DiagnosticAgentDevice = Depends(require_authenticated_agent),
    db: Session = Depends(get_db),
) -> DiagnosticJobRead:
    response.headers["Cache-Control"] = "no-store"
    try:
        return update_agent_job_status(db, device=device, job_id=job_id, payload=payload)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RoleScopeViolationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except DomainValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/jobs/{job_id}/result",
    response_model=DiagnosticJobRead,
    status_code=status.HTTP_200_OK,
    summary="Submit terminal diagnostic job outcome and sanitized output",
)
def agent_submit_job_result(
    job_id: uuid.UUID,
    payload: AgentJobResultSubmitRequest,
    response: Response,
    device: DiagnosticAgentDevice = Depends(require_authenticated_agent),
    db: Session = Depends(get_db),
) -> DiagnosticJobRead:
    response.headers["Cache-Control"] = "no-store"
    try:
        return submit_agent_job_result(db, device=device, job_id=job_id, payload=payload)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RoleScopeViolationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except DomainValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
