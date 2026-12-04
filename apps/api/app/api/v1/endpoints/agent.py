"""Outbound-authenticated endpoints for NextTrace Local Diagnostic Agent."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import extract_client_ip, get_app_settings, get_db
from app.core.config import Settings
from app.core.domain_errors import DomainValidationError, RoleScopeViolationError
from app.models.agent import DiagnosticAgentDevice
from app.schemas.agent import (
    AgentEnrollRequest,
    AgentEnrollResponse,
    AgentHeartbeatRequest,
    AgentHeartbeatResponse,
    AgentNextJobResponse,
)
from app.security.tokens import hash_client_ip
from app.services.agent import (
    authenticate_agent_bearer_token,
    enroll_agent_device,
    poll_next_agent_job,
    record_agent_heartbeat,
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
    summary="Exchange a single-use pairing code for a device credential",
)
def agent_enroll(
    payload: AgentEnrollRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> AgentEnrollResponse:
    """Enroll a local diagnostic agent using a single-use pairing code."""
    response.headers["Cache-Control"] = "no-store"
    try:
        return enroll_agent_device(db, payload=payload)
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
    summary="Poll for the next authorized diagnostic job protocol envelope (no execution in M06)",
)
def agent_jobs_next(
    response: Response,
    device: DiagnosticAgentDevice = Depends(require_authenticated_agent),
    db: Session = Depends(get_db),
) -> AgentNextJobResponse:
    """Return at most one valid, non-expired, allowlisted job envelope for the device."""
    response.headers["Cache-Control"] = "no-store"
    return poll_next_agent_job(db, device=device)
