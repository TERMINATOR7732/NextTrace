"""Service layer for local diagnostic agent enrollment, authentication, heartbeat, and jobs."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.authorization.service import resolve_global_authorization
from app.core.domain_errors import DomainValidationError, NotFoundError, RoleScopeViolationError
from app.core.logging import get_correlation_id
from app.models.agent import DiagnosticAgentDevice, DiagnosticAgentJob
from app.models.enums import (
    AccountStatus,
    AccountType,
    AgentDeviceStatus,
    AgentJobStatus,
    AuthAuditOutcome,
    AuthEventType,
    RoleKey,
)
from app.models.mixins import utc_now
from app.models.user import User
from app.repositories.agent import AgentJobRepository, AgentRepository
from app.repositories.auth import AuthAuditRepository
from app.schemas.agent import (
    ALLOWLISTED_M06_CAPABILITIES,
    AgentDeviceRead,
    AgentEnrollmentCodeCreateRequest,
    AgentEnrollmentCodeCreateResponse,
    AgentEnrollRequest,
    AgentEnrollResponse,
    AgentHeartbeatRequest,
    AgentHeartbeatResponse,
    AgentJobEnvelope,
    AgentNextJobResponse,
    AgentRevokeResponse,
)
from app.services.diagnostic_registry import CAPABILITY_REGISTRY
from app.services.internal_ticket import list_authorized_support_organization_ids
from app.tenancy.context import set_postgres_tenant_context
from app.tenancy.service import resolve_tenant_context

DEFAULT_HEARTBEAT_INTERVAL_SECONDS = 60
STALE_HEARTBEAT_SECONDS = 180

_ENROLLMENT_ALLOWED_PERMISSIONS = frozenset(
    {"support.diagnostics.execute", "platform.users.manage"}
)
_ADMIN_DEVICE_VIEW_ROLES = frozenset({RoleKey.PLATFORM_ADMIN, RoleKey.SUPPORT_MANAGER})


def hash_agent_secret(raw_secret: str) -> str:
    """Compute SHA-256 hex digest of an enrollment code or device credential."""
    return hashlib.sha256(raw_secret.encode("utf-8")).hexdigest()


def _ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _is_device_stale(device: DiagnosticAgentDevice, *, now: datetime) -> bool:
    if device.status != AgentDeviceStatus.ACTIVE.value or device.last_seen_at is None:
        return True
    last_seen = _ensure_utc(device.last_seen_at)
    return (now - last_seen) > timedelta(seconds=STALE_HEARTBEAT_SECONDS)


def to_agent_device_read(
    device: DiagnosticAgentDevice,
    *,
    now: datetime | None = None,
) -> AgentDeviceRead:
    """Map ORM DiagnosticAgentDevice into safe internal DTO (no credential hash or email)."""
    current = now or utc_now()
    owner_name = (
        str(device.owner.display_name) if device.owner is not None else "Unknown Engineer"
    )
    return AgentDeviceRead(
        id=device.id,
        owner_user_id=device.owner_user_id,
        owner_display_name=owner_name,
        device_name=device.device_name,
        status=AgentDeviceStatus(device.status),
        agent_version=device.agent_version,
        os_family=device.os_family,
        os_version=device.os_version,
        capabilities=list(device.capabilities_json or []),
        health_status=device.health_status,
        last_seen_at=device.last_seen_at,
        is_stale=_is_device_stale(device, now=current),
        revoked_at=device.revoked_at,
        created_at=device.created_at,
        updated_at=device.updated_at,
    )


def create_agent_enrollment_code(
    session: Session,
    *,
    actor: User,
    payload: AgentEnrollmentCodeCreateRequest,
) -> AgentEnrollmentCodeCreateResponse:
    """Issue a short-lived, single-use pairing code for an authorized internal user."""
    if (
        actor.account_type != AccountType.INTERNAL.value
        or actor.status != AccountStatus.ACTIVE.value
    ):
        raise RoleScopeViolationError("Only active internal accounts may create enrollment codes.")

    _, perms = resolve_global_authorization(session, user=actor)
    if not any(p in perms for p in _ENROLLMENT_ALLOWED_PERMISSIONS):
        raise RoleScopeViolationError("Missing permission to enroll diagnostic agents.")

    raw_code = f"NT-AG-{secrets.token_urlsafe(24)}"
    expires_at = utc_now() + timedelta(minutes=payload.expires_in_minutes)
    repo = AgentRepository(session)
    record = repo.create_enrollment_code(
        created_by_user_id=actor.id,
        code_hash=hash_agent_secret(raw_code),
        device_name_hint=payload.device_name_hint,
        expires_at=expires_at,
    )
    AuthAuditRepository(session).record(
        event_type=AuthEventType.AGENT_ENROLLMENT_CODE_CREATED.value,
        outcome=AuthAuditOutcome.SUCCESS.value,
        user_id=actor.id,
        correlation_id=get_correlation_id(),
        reason=f"code_id:{record.id}",
    )
    session.commit()
    return AgentEnrollmentCodeCreateResponse(
        code_id=record.id,
        enrollment_code=raw_code,
        device_name_hint=record.device_name_hint,
        expires_at=record.expires_at,
    )


def enroll_agent_device(
    session: Session,
    *,
    payload: AgentEnrollRequest,
) -> AgentEnrollResponse:
    """Exchange a single-use pairing code for a device-bound Bearer credential."""
    now = utc_now()
    repo = AgentRepository(session)
    code_record = repo.get_enrollment_code_by_hash(hash_agent_secret(payload.enrollment_code))
    if code_record is None or code_record.used_at is not None:
        raise DomainValidationError("Invalid or already used enrollment code.")
    if _ensure_utc(code_record.expires_at) <= now:
        raise DomainValidationError("Enrollment code has expired.")

    owner = code_record.created_by
    if (
        owner is None
        or owner.account_type != AccountType.INTERNAL.value
        or owner.status != AccountStatus.ACTIVE.value
    ):
        raise RoleScopeViolationError("Enrollment code owner is not an active internal account.")

    _, owner_perms = resolve_global_authorization(session, user=owner)
    if not any(p in owner_perms for p in _ENROLLMENT_ALLOWED_PERMISSIONS):
        raise RoleScopeViolationError("Enrollment code owner lacks agent enrollment permission.")

    if payload.device_id is not None and repo.get_device_by_id(payload.device_id) is not None:
        raise DomainValidationError("Device identifier is already registered.")

    raw_device_token = f"ntd_{secrets.token_urlsafe(32)}"
    device = repo.create_device(
        device_id=payload.device_id,
        owner_user_id=owner.id,
        device_name=payload.device_name,
        credential_hash=hash_agent_secret(raw_device_token),
        agent_version=payload.agent_version,
        os_family=payload.os_family,
        os_version=payload.os_version,
        capabilities=[c for c in payload.capabilities if c in ALLOWLISTED_M06_CAPABILITIES],
    )
    code_record.used_at = now
    code_record.used_by_device_id = device.id

    AuthAuditRepository(session).record(
        event_type=AuthEventType.AGENT_ENROLLED.value,
        outcome=AuthAuditOutcome.SUCCESS.value,
        user_id=owner.id,
        correlation_id=get_correlation_id(),
        reason=f"device:{device.id}",
    )
    session.commit()
    return AgentEnrollResponse(
        device_id=device.id,
        device_token=raw_device_token,
        device_name=device.device_name,
        owner_display_name=str(owner.display_name),
        heartbeat_interval_seconds=DEFAULT_HEARTBEAT_INTERVAL_SECONDS,
    )


def authenticate_agent_bearer_token(
    session: Session,
    *,
    raw_token: str | None,
    client_ip_hash: str | None = None,
) -> DiagnosticAgentDevice | None:
    """Authenticate an outbound agent Bearer token (completely separate from browser cookies)."""
    if not raw_token:
        return None
    repo = AgentRepository(session)
    device = repo.get_device_by_credential_hash(hash_agent_secret(raw_token))
    if device is None or device.status != AgentDeviceStatus.ACTIVE.value:
        AuthAuditRepository(session).record(
            event_type=AuthEventType.AGENT_AUTH_FAILED.value,
            outcome=AuthAuditOutcome.FAILURE.value,
            user_id=device.owner_user_id if device is not None else None,
            correlation_id=get_correlation_id(),
            reason="invalid_or_revoked_device_token",
            client_ip_hash=client_ip_hash,
        )
        session.commit()
        return None

    owner = device.owner
    if (
        owner is None
        or owner.account_type != AccountType.INTERNAL.value
        or owner.status != AccountStatus.ACTIVE.value
    ):
        AuthAuditRepository(session).record(
            event_type=AuthEventType.AGENT_AUTH_FAILED.value,
            outcome=AuthAuditOutcome.FAILURE.value,
            user_id=device.owner_user_id,
            correlation_id=get_correlation_id(),
            reason="inactive_device_owner",
            client_ip_hash=client_ip_hash,
        )
        session.commit()
        return None

    return device


def record_agent_heartbeat(
    session: Session,
    *,
    device: DiagnosticAgentDevice,
    payload: AgentHeartbeatRequest,
) -> AgentHeartbeatResponse:
    """Update server-authoritative last_seen_at and bounded device health metadata."""
    now = utc_now()
    device.agent_version = payload.agent_version
    device.os_family = payload.os_family
    device.os_version = payload.os_version
    device.health_status = payload.health_status
    device.capabilities_json = [
        c for c in payload.capabilities if c in ALLOWLISTED_M06_CAPABILITIES
    ]
    device.last_seen_at = now
    device.updated_at = now
    session.commit()
    return AgentHeartbeatResponse(
        device_id=device.id,
        status=AgentDeviceStatus(device.status),
        last_seen_at=now,
        heartbeat_interval_seconds=DEFAULT_HEARTBEAT_INTERVAL_SECONDS,
    )


def list_agent_devices(
    session: Session,
    *,
    actor: User,
) -> list[AgentDeviceRead]:
    """List enrolled devices (all for Support Manager/Platform Admin, own for PSE)."""
    roles, _ = resolve_global_authorization(session, user=actor)
    can_view_all = any(r in _ADMIN_DEVICE_VIEW_ROLES for r in roles)
    repo = AgentRepository(session)
    devices = repo.list_devices(owner_user_id=None if can_view_all else actor.id)
    now = utc_now()
    return [to_agent_device_read(d, now=now) for d in devices]


def get_agent_device(
    session: Session,
    *,
    actor: User,
    device_id: uuid.UUID,
) -> AgentDeviceRead:
    """Fetch a single device if owned by actor or actor is Support Manager / Platform Admin."""
    device = AgentRepository(session).get_device_by_id(device_id)
    if device is None:
        raise NotFoundError("Diagnostic agent device not found.")
    roles, _ = resolve_global_authorization(session, user=actor)
    if device.owner_user_id != actor.id and not any(r in _ADMIN_DEVICE_VIEW_ROLES for r in roles):
        raise RoleScopeViolationError("Not authorized to view this diagnostic agent device.")
    return to_agent_device_read(device)


def revoke_agent_device(
    session: Session,
    *,
    actor: User,
    device_id: uuid.UUID,
) -> AgentRevokeResponse:
    """Immediately revoke an enrolled diagnostic agent device."""
    device = AgentRepository(session).get_device_by_id(device_id)
    if device is None:
        raise NotFoundError("Diagnostic agent device not found.")
    roles, _ = resolve_global_authorization(session, user=actor)
    if device.owner_user_id != actor.id and not any(r in _ADMIN_DEVICE_VIEW_ROLES for r in roles):
        raise RoleScopeViolationError("Not authorized to revoke this diagnostic agent device.")

    now = utc_now()
    if device.status != AgentDeviceStatus.REVOKED.value:
        device.status = AgentDeviceStatus.REVOKED.value
        device.revoked_at = now
        device.revoked_by_user_id = actor.id
        device.updated_at = now
        AuthAuditRepository(session).record(
            event_type=AuthEventType.AGENT_REVOKED.value,
            outcome=AuthAuditOutcome.SUCCESS.value,
            user_id=actor.id,
            correlation_id=get_correlation_id(),
            reason=f"device:{device.id}",
        )
        session.commit()
    return AgentRevokeResponse(
        device_id=device.id,
        status=AgentDeviceStatus(device.status),
        revoked_at=device.revoked_at or now,
    )


def _to_job_envelope(job: DiagnosticAgentJob) -> AgentJobEnvelope:
    spec = CAPABILITY_REGISTRY.get(job.capability_id)
    return AgentJobEnvelope(
        protocol_version=job.protocol_version,
        job_id=job.id,
        ticket_id=job.ticket_id,
        organization_id=job.organization_id,
        issued_by_user_id=job.issued_by_user_id,
        capability_id=job.capability_id,
        capability_version=job.capability_version,
        status=AgentJobStatus(job.status),
        correlation_id=job.correlation_id,
        nonce=job.nonce,
        parameters=job.parameters_json or {},
        target_policy=job.target_policy_json,
        timeout_seconds=spec.timeout_seconds if spec else 10,
        output_limit_bytes=spec.output_limit_bytes if spec else 32768,
        requires_sandbox=spec.requires_sandbox if spec else True,
        expires_at=job.expires_at,
        created_at=job.created_at,
    )


def poll_next_agent_job(
    session: Session,
    *,
    device: DiagnosticAgentDevice,
) -> AgentNextJobResponse:
    """Deliver or atomically claim at most one valid, non-expired, allowlisted job."""
    owner = device.owner
    if owner is None:
        return AgentNextJobResponse(protocol_version="1.0", job=None)

    authorized_orgs = list_authorized_support_organization_ids(session, user=owner)
    if not authorized_orgs:
        return AgentNextJobResponse(protocol_version="1.0", job=None)

    now = utc_now()
    job_repo = AgentJobRepository(session)
    for org_id in authorized_orgs:
        set_postgres_tenant_context(session, organization_id=org_id, actor_user_id=owner.id)
        tenant_ctx = resolve_tenant_context(session, user=owner, organization_id=org_id)
        if tenant_ctx is None:
            continue
        pending = job_repo.list_pending_for_device_in_tenant(tenant_ctx, device_id=device.id)
        for job in pending:
            if _ensure_utc(job.expires_at) <= now:
                job.status = AgentJobStatus.EXPIRED.value
                continue
            if job.capability_id not in ALLOWLISTED_M06_CAPABILITIES:
                job.status = AgentJobStatus.REJECTED.value
                continue
            if job.status == AgentJobStatus.QUEUED.value:
                if not job_repo.atomic_claim_job(
                    tenant_ctx, job_id=job.id, device_id=device.id, now=now
                ):
                    continue
                AuthAuditRepository(session).record(
                    event_type=AuthEventType.DIAGNOSTIC_JOB_CLAIMED.value,
                    outcome=AuthAuditOutcome.SUCCESS.value,
                    user_id=device.owner_user_id,
                    correlation_id=job.correlation_id,
                    reason=f"job:{job.id}:device:{device.id}",
                )
                session.commit()
                session.refresh(job)
                return AgentNextJobResponse(protocol_version="1.0", job=_to_job_envelope(job))

            job.status = AgentJobStatus.DELIVERED.value
            session.commit()
            return AgentNextJobResponse(protocol_version="1.0", job=_to_job_envelope(job))

    session.commit()
    return AgentNextJobResponse(protocol_version="1.0", job=None)
