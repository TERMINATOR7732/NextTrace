"""Service layer for M07 sandboxed diagnostic job lifecycle, evidence, and audit."""

from __future__ import annotations

import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.authorization.service import resolve_global_authorization
from app.core.domain_errors import DomainValidationError, NotFoundError, RoleScopeViolationError
from app.core.logging import get_correlation_id, redact_sensitive_text
from app.models.agent import DiagnosticAgentDevice, DiagnosticAgentJob
from app.models.enums import (
    AccountStatus,
    AccountType,
    AgentDeviceStatus,
    AgentJobStatus,
    AuthAuditOutcome,
    AuthEventType,
    EvidenceCategory,
    EvidenceClassification,
    EvidenceVisibility,
    TicketActivityType,
    TicketActivityVisibility,
)
from app.models.mixins import utc_now
from app.models.ticket import InvestigationEvidence, TicketActivityEvent
from app.models.user import User
from app.repositories.agent import AgentJobRepository, AgentRepository
from app.repositories.auth import AuthAuditRepository
from app.repositories.ticket import TicketRepository
from app.schemas.agent import (
    AgentJobEnvelope,
    AgentJobResultSubmitRequest,
    AgentJobStatusUpdateRequest,
    DiagnosticCapabilityRead,
    DiagnosticJobCreateRequest,
    DiagnosticJobRead,
)
from app.services.diagnostic_registry import (
    CAPABILITY_REGISTRY,
    validate_and_authorize_diagnostic_request,
)
from app.services.internal_ticket import list_authorized_support_organization_ids
from app.tenancy.context import set_postgres_tenant_context
from app.tenancy.service import resolve_tenant_context

MAX_RESULT_BYTES = 65_536

_TERMINAL_JOB_STATUSES = frozenset(
    {
        AgentJobStatus.SUCCEEDED.value,
        AgentJobStatus.FAILED.value,
        AgentJobStatus.REJECTED.value,
        AgentJobStatus.TIMED_OUT.value,
        AgentJobStatus.CANCELLED.value,
        AgentJobStatus.EXPIRED.value,
        AgentJobStatus.SANDBOX_UNAVAILABLE.value,
        AgentJobStatus.DELIVERED.value,
    }
)

_ALLOWED_STATUS_TRANSITIONS: dict[str, set[str]] = {
    AgentJobStatus.QUEUED.value: {
        AgentJobStatus.CLAIMED.value,
        AgentJobStatus.CANCELLED.value,
        AgentJobStatus.EXPIRED.value,
        AgentJobStatus.REJECTED.value,
    },
    AgentJobStatus.PENDING.value: {
        AgentJobStatus.CLAIMED.value,
        AgentJobStatus.DELIVERED.value,
        AgentJobStatus.CANCELLED.value,
        AgentJobStatus.EXPIRED.value,
        AgentJobStatus.REJECTED.value,
    },
    AgentJobStatus.CLAIMED.value: {
        AgentJobStatus.VALIDATING.value,
        AgentJobStatus.RUNNING.value,
        AgentJobStatus.SUCCEEDED.value,
        AgentJobStatus.FAILED.value,
        AgentJobStatus.REJECTED.value,
        AgentJobStatus.TIMED_OUT.value,
        AgentJobStatus.SANDBOX_UNAVAILABLE.value,
        AgentJobStatus.CANCELLED.value,
    },
    AgentJobStatus.VALIDATING.value: {
        AgentJobStatus.RUNNING.value,
        AgentJobStatus.SUCCEEDED.value,
        AgentJobStatus.FAILED.value,
        AgentJobStatus.REJECTED.value,
        AgentJobStatus.TIMED_OUT.value,
        AgentJobStatus.SANDBOX_UNAVAILABLE.value,
        AgentJobStatus.CANCELLED.value,
    },
    AgentJobStatus.RUNNING.value: {
        AgentJobStatus.SUCCEEDED.value,
        AgentJobStatus.FAILED.value,
        AgentJobStatus.REJECTED.value,
        AgentJobStatus.TIMED_OUT.value,
        AgentJobStatus.SANDBOX_UNAVAILABLE.value,
        AgentJobStatus.CANCELLED.value,
    },
}


def _ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _redact_structure(value: Any) -> Any:
    if isinstance(value, str):
        return redact_sensitive_text(value)
    if isinstance(value, list):
        return [_redact_structure(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _redact_structure(v) for k, v in value.items()}
    return value


def _to_diagnostic_job_read(job: DiagnosticAgentJob) -> DiagnosticJobRead:
    device_name = job.device.device_name if job.device else "unknown-device"
    issuer_name = job.issued_by.display_name if job.issued_by else "unknown-engineer"
    return DiagnosticJobRead(
        id=job.id,
        organization_id=job.organization_id,
        ticket_id=job.ticket_id,
        device_id=job.device_id,
        device_name=device_name,
        issued_by_user_id=job.issued_by_user_id,
        issued_by_display_name=issuer_name,
        capability_id=job.capability_id,
        capability_version=job.capability_version,
        status=AgentJobStatus(job.status),
        correlation_id=job.correlation_id,
        parameters=job.parameters_json or {},
        result=job.result_json,
        error_code=job.error_code,
        error_message=job.error_message,
        evidence_id=job.evidence_id,
        sandbox_provider=job.sandbox_provider,
        image_digest=job.image_digest,
        duration_ms=job.duration_ms,
        claimed_at=job.claimed_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
        cancelled_at=job.cancelled_at,
        expires_at=job.expires_at,
        created_at=job.created_at,
    )


def list_diagnostic_capabilities() -> list[DiagnosticCapabilityRead]:
    """Return all server-registered M07 diagnostic capabilities."""
    return [
        DiagnosticCapabilityRead(
            capability_id=spec.capability_id,
            version=spec.version,
            name=spec.name,
            description=spec.description,
            risk_classification=spec.risk_classification,
            required_permission=spec.required_permission,
            timeout_seconds=spec.timeout_seconds,
            output_limit_bytes=spec.output_limit_bytes,
            requires_sandbox=spec.requires_sandbox,
            requires_network=spec.requires_network,
        )
        for spec in CAPABILITY_REGISTRY.values()
    ]


def _resolve_ticket_tenant(
    session: Session,
    *,
    actor: User,
    ticket_id: uuid.UUID,
) -> tuple[Any, Any]:
    if (
        actor.account_type != AccountType.INTERNAL.value
        or actor.status != AccountStatus.ACTIVE.value
    ):
        raise RoleScopeViolationError("Internal active account required.")
    _, global_permissions = resolve_global_authorization(session, user=actor)
    if "support.diagnostics.execute" not in global_permissions:
        raise RoleScopeViolationError("Missing support.diagnostics.execute permission.")

    authorized_orgs = list_authorized_support_organization_ids(session, user=actor)
    if not authorized_orgs:
        raise RoleScopeViolationError("No active organization support grant.")

    ticket_repo = TicketRepository(session)
    for org_id in authorized_orgs:
        set_postgres_tenant_context(session, organization_id=org_id, actor_user_id=actor.id)
        tenant_ctx = resolve_tenant_context(session, user=actor, organization_id=org_id)
        if tenant_ctx is None:
            continue
        ticket = ticket_repo.get_by_id_for_tenant(tenant_ctx, ticket_id=ticket_id)
        if ticket is not None:
            return tenant_ctx, ticket

    raise NotFoundError("Ticket not found within your authorized support scope.")


def create_diagnostic_job(
    session: Session,
    *,
    actor: User,
    ticket_id: uuid.UUID,
    payload: DiagnosticJobCreateRequest,
) -> DiagnosticJobRead:
    """Validate permissions, support grant, device, capability, and target policy, then queue."""
    tenant_ctx, ticket = _resolve_ticket_tenant(session, actor=actor, ticket_id=ticket_id)

    device = AgentRepository(session).get_device_by_id(payload.device_id)
    if device is None:
        raise NotFoundError("Diagnostic agent device not found.")
    if device.status != AgentDeviceStatus.ACTIVE.value:
        raise DomainValidationError("Diagnostic agent device is revoked or inactive.")
    if device.owner_user_id != actor.id:
        raise RoleScopeViolationError(
            "You may only dispatch diagnostics to your own enrolled device."
        )

    spec, clean_params, target_policy = validate_and_authorize_diagnostic_request(
        session,
        organization_id=ticket.organization_id,
        capability_id=payload.capability_id,
        raw_parameters=payload.parameters,
    )

    now = utc_now()
    correlation_id = get_correlation_id() or str(uuid.uuid4())
    nonce = secrets.token_urlsafe(24)
    expires_at = now + timedelta(minutes=payload.expires_in_minutes)

    job = AgentJobRepository(session).create_job(
        tenant_ctx,
        ticket_id=ticket.id,
        device_id=device.id,
        issued_by_user_id=actor.id,
        capability_id=spec.capability_id,
        capability_version=spec.version,
        parameters_json=clean_params,
        target_policy_json=target_policy,
        correlation_id=correlation_id,
        nonce=nonce,
        expires_at=expires_at,
        status=AgentJobStatus.QUEUED.value,
    )

    session.add(
        TicketActivityEvent(
            organization_id=ticket.organization_id,
            ticket_id=ticket.id,
            actor_user_id=actor.id,
            event_type=TicketActivityType.DIAGNOSTIC_JOB_CREATED.value,
            visibility=TicketActivityVisibility.INTERNAL_ONLY.value,
            summary=f"Queued diagnostic '{spec.capability_id}' on device '{device.device_name}'.",
            new_value=str(job.id),
        )
    )
    AuthAuditRepository(session).record(
        event_type=AuthEventType.DIAGNOSTIC_JOB_CREATED.value,
        outcome=AuthAuditOutcome.SUCCESS.value,
        user_id=actor.id,
        correlation_id=correlation_id,
        reason=f"job:{job.id}:cap:{spec.capability_id}",
    )
    session.commit()
    reloaded = AgentJobRepository(session).get_by_id_in_tenant(tenant_ctx, job_id=job.id)
    if reloaded is None:
        raise NotFoundError("Diagnostic job not found after creation.")
    return _to_diagnostic_job_read(reloaded)


def list_ticket_diagnostic_jobs(
    session: Session,
    *,
    actor: User,
    ticket_id: uuid.UUID,
) -> list[DiagnosticJobRead]:
    tenant_ctx, _ = _resolve_ticket_tenant(session, actor=actor, ticket_id=ticket_id)
    jobs = AgentJobRepository(session).list_for_ticket_in_tenant(tenant_ctx, ticket_id=ticket_id)
    return [_to_diagnostic_job_read(job) for job in jobs]


def get_diagnostic_job(
    session: Session,
    *,
    actor: User,
    job_id: uuid.UUID,
) -> DiagnosticJobRead:
    if (
        actor.account_type != AccountType.INTERNAL.value
        or actor.status != AccountStatus.ACTIVE.value
    ):
        raise RoleScopeViolationError("Internal active account required.")
    _, global_permissions = resolve_global_authorization(session, user=actor)
    if "support.diagnostics.execute" not in global_permissions:
        raise RoleScopeViolationError("Missing support.diagnostics.execute permission.")

    authorized_orgs = list_authorized_support_organization_ids(session, user=actor)
    job_repo = AgentJobRepository(session)
    for org_id in authorized_orgs:
        set_postgres_tenant_context(session, organization_id=org_id, actor_user_id=actor.id)
        tenant_ctx = resolve_tenant_context(session, user=actor, organization_id=org_id)
        if tenant_ctx is None:
            continue
        job = job_repo.get_by_id_in_tenant(tenant_ctx, job_id=job_id)
        if job is not None:
            return _to_diagnostic_job_read(job)
    raise NotFoundError("Diagnostic job not found within your authorized support scope.")


def cancel_diagnostic_job(
    session: Session,
    *,
    actor: User,
    job_id: uuid.UUID,
) -> DiagnosticJobRead:
    if (
        actor.account_type != AccountType.INTERNAL.value
        or actor.status != AccountStatus.ACTIVE.value
    ):
        raise RoleScopeViolationError("Internal active account required.")
    _, global_permissions = resolve_global_authorization(session, user=actor)
    if "support.diagnostics.execute" not in global_permissions:
        raise RoleScopeViolationError("Missing support.diagnostics.execute permission.")

    authorized_orgs = list_authorized_support_organization_ids(session, user=actor)
    job_repo = AgentJobRepository(session)
    for org_id in authorized_orgs:
        set_postgres_tenant_context(session, organization_id=org_id, actor_user_id=actor.id)
        tenant_ctx = resolve_tenant_context(session, user=actor, organization_id=org_id)
        if tenant_ctx is None:
            continue
        job = job_repo.get_by_id_in_tenant(tenant_ctx, job_id=job_id)
        if job is None:
            continue
        if job.status in _TERMINAL_JOB_STATUSES:
            raise DomainValidationError("Cannot cancel a diagnostic job that has already finished.")
        now = utc_now()
        job.status = AgentJobStatus.CANCELLED.value
        job.cancelled_at = now
        job.completed_at = now
        session.add(
            TicketActivityEvent(
                organization_id=job.organization_id,
                ticket_id=job.ticket_id,
                actor_user_id=actor.id,
                event_type=TicketActivityType.DIAGNOSTIC_JOB_CANCELLED.value,
                visibility=TicketActivityVisibility.INTERNAL_ONLY.value,
                summary=f"Cancelled diagnostic '{job.capability_id}'.",
                new_value=str(job.id),
            )
        )
        AuthAuditRepository(session).record(
            event_type=AuthEventType.DIAGNOSTIC_JOB_CANCELLED.value,
            outcome=AuthAuditOutcome.SUCCESS.value,
            user_id=actor.id,
            correlation_id=job.correlation_id,
            reason=f"job:{job.id}",
        )
        session.commit()
        return _to_diagnostic_job_read(job)

    raise NotFoundError("Diagnostic job not found within your authorized support scope.")


def _load_authorized_agent_job(
    session: Session,
    *,
    device: DiagnosticAgentDevice,
    job_id: uuid.UUID,
) -> tuple[Any, DiagnosticAgentJob]:
    if device.status != AgentDeviceStatus.ACTIVE.value:
        raise RoleScopeViolationError("Device is revoked or inactive.")
    owner = device.owner
    if owner is None or owner.status != AccountStatus.ACTIVE.value:
        raise RoleScopeViolationError("Device owner is inactive.")

    job = AgentJobRepository(session).get_by_id_raw(job_id)
    if job is None:
        raise NotFoundError("Diagnostic job not found.")
    if job.device_id != device.id:
        raise RoleScopeViolationError("Device is not authorized for this diagnostic job.")

    set_postgres_tenant_context(
        session, organization_id=job.organization_id, actor_user_id=owner.id
    )
    tenant_ctx = resolve_tenant_context(session, user=owner, organization_id=job.organization_id)
    if tenant_ctx is None:
        raise RoleScopeViolationError("Device owner lacks active support grant for job tenant.")
    return tenant_ctx, job


def claim_agent_job(
    session: Session,
    *,
    device: DiagnosticAgentDevice,
    job_id: uuid.UUID,
) -> AgentJobEnvelope:
    """Atomically claim a queued diagnostic job for an authorized active device."""
    tenant_ctx, job = _load_authorized_agent_job(session, device=device, job_id=job_id)
    now = utc_now()
    if _ensure_utc(job.expires_at) <= now:
        job.status = AgentJobStatus.EXPIRED.value
        session.commit()
        raise DomainValidationError("Diagnostic job has expired.")

    claimed = AgentJobRepository(session).atomic_claim_job(
        tenant_ctx,
        job_id=job.id,
        device_id=device.id,
        now=now,
    )
    if not claimed:
        raise DomainValidationError("Diagnostic job was already claimed or is no longer queued.")

    AuthAuditRepository(session).record(
        event_type=AuthEventType.DIAGNOSTIC_JOB_CLAIMED.value,
        outcome=AuthAuditOutcome.SUCCESS.value,
        user_id=device.owner_user_id,
        correlation_id=job.correlation_id,
        reason=f"job:{job.id}:device:{device.id}",
    )
    session.commit()
    session.refresh(job)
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


def update_agent_job_status(
    session: Session,
    *,
    device: DiagnosticAgentDevice,
    job_id: uuid.UUID,
    payload: AgentJobStatusUpdateRequest,
) -> DiagnosticJobRead:
    """Validate and record an agent progress transition (VALIDATING / RUNNING)."""
    _, job = _load_authorized_agent_job(session, device=device, job_id=job_id)
    now = utc_now()
    if _ensure_utc(job.expires_at) <= now:
        job.status = AgentJobStatus.EXPIRED.value
        session.commit()
        raise DomainValidationError("Diagnostic job has expired.")

    allowed_next = _ALLOWED_STATUS_TRANSITIONS.get(job.status, set())
    if payload.status not in allowed_next:
        raise DomainValidationError(
            f"Invalid diagnostic job state transition: {job.status} -> {payload.status}"
        )

    job.status = payload.status
    if payload.sandbox_provider:
        job.sandbox_provider = payload.sandbox_provider
    if payload.image_digest:
        job.image_digest = payload.image_digest
    if payload.status == AgentJobStatus.RUNNING.value and job.started_at is None:
        job.started_at = now
        AuthAuditRepository(session).record(
            event_type=AuthEventType.DIAGNOSTIC_JOB_STARTED.value,
            outcome=AuthAuditOutcome.SUCCESS.value,
            user_id=device.owner_user_id,
            correlation_id=job.correlation_id,
            reason=f"job:{job.id}:device:{device.id}",
        )

    session.commit()
    return _to_diagnostic_job_read(job)


def submit_agent_job_result(
    session: Session,
    *,
    device: DiagnosticAgentDevice,
    job_id: uuid.UUID,
    payload: AgentJobResultSubmitRequest,
) -> DiagnosticJobRead:
    """Validate, redact, persist terminal job outcome, and create internal evidence on success."""
    _, job = _load_authorized_agent_job(session, device=device, job_id=job_id)
    if job.status in _TERMINAL_JOB_STATUSES:
        raise DomainValidationError("Diagnostic job result has already been recorded.")

    allowed_next = _ALLOWED_STATUS_TRANSITIONS.get(job.status, set())
    if payload.status not in allowed_next:
        raise DomainValidationError(
            f"Invalid diagnostic job completion transition: {job.status} -> {payload.status}"
        )

    sanitized_output = _redact_structure(payload.output) if payload.output is not None else None
    if sanitized_output is not None:
        serialized = json.dumps(sanitized_output).encode("utf-8")
        if len(serialized) > MAX_RESULT_BYTES:
            raise DomainValidationError("Diagnostic result payload exceeds maximum allowed size.")

    now = utc_now()
    job.status = payload.status
    job.duration_ms = payload.duration_ms
    job.sandbox_provider = payload.sandbox_provider or job.sandbox_provider
    job.image_digest = payload.image_digest or job.image_digest
    job.result_json = sanitized_output
    job.error_code = payload.error_code
    job.error_message = (
        redact_sensitive_text(payload.error_message) if payload.error_message else None
    )
    job.completed_at = now

    if payload.status == AgentJobStatus.SUCCEEDED.value:
        evidence = InvestigationEvidence(
            organization_id=job.organization_id,
            ticket_id=job.ticket_id,
            created_by_user_id=job.issued_by_user_id,
            category=EvidenceCategory.API_SUMMARY.value,
            title=f"Diagnostic Result: {job.capability_id} ({device.device_name})",
            description=(
                f"Executed {job.capability_id} v{job.capability_version} on device "
                f"{device.device_name} (agent v{device.agent_version}) in {payload.duration_ms}ms."
            ),
            content=json.dumps(sanitized_output or {}, indent=2),
            source_reference=f"diagnostic-job:{job.id}",
            classification=EvidenceClassification.RELEVANT.value,
            visibility=EvidenceVisibility.INTERNAL_ONLY.value,
            metadata_json={
                "diagnostic_job_id": str(job.id),
                "capability_id": job.capability_id,
                "capability_version": job.capability_version,
                "device_id": str(device.id),
                "device_name": device.device_name,
                "agent_version": device.agent_version,
                "correlation_id": job.correlation_id,
                "duration_ms": payload.duration_ms,
                "sandbox_provider": job.sandbox_provider,
                "image_digest": job.image_digest,
            },
        )
        session.add(evidence)
        session.flush()
        job.evidence_id = evidence.id

        session.add(
            TicketActivityEvent(
                organization_id=job.organization_id,
                ticket_id=job.ticket_id,
                actor_user_id=job.issued_by_user_id,
                event_type=TicketActivityType.DIAGNOSTIC_JOB_COMPLETED.value,
                visibility=TicketActivityVisibility.INTERNAL_ONLY.value,
                summary=(
                    f"Diagnostic '{job.capability_id}' succeeded on '{device.device_name}' "
                    f"and recorded internal evidence."
                ),
                new_value=str(evidence.id),
            )
        )
        audit_event = AuthEventType.DIAGNOSTIC_JOB_COMPLETED.value
        audit_outcome = AuthAuditOutcome.SUCCESS.value
    else:
        # Never fabricate evidence on failed, timed_out, rejected, or sandbox_unavailable runs
        session.add(
            TicketActivityEvent(
                organization_id=job.organization_id,
                ticket_id=job.ticket_id,
                actor_user_id=job.issued_by_user_id,
                event_type=TicketActivityType.DIAGNOSTIC_JOB_FAILED.value,
                visibility=TicketActivityVisibility.INTERNAL_ONLY.value,
                summary=(
                    f"Diagnostic '{job.capability_id}' ended with status '{payload.status}' "
                    f"on '{device.device_name}'."
                ),
                new_value=payload.error_code or payload.status,
            )
        )
        audit_map = {
            AgentJobStatus.TIMED_OUT.value: AuthEventType.DIAGNOSTIC_JOB_TIMED_OUT.value,
            AgentJobStatus.REJECTED.value: AuthEventType.DIAGNOSTIC_JOB_REJECTED.value,
            AgentJobStatus.SANDBOX_UNAVAILABLE.value: (
                AuthEventType.DIAGNOSTIC_SANDBOX_UNAVAILABLE.value
            ),
        }
        audit_event = audit_map.get(payload.status, AuthEventType.DIAGNOSTIC_JOB_FAILED.value)
        audit_outcome = AuthAuditOutcome.FAILURE.value

    AuthAuditRepository(session).record(
        event_type=audit_event,
        outcome=audit_outcome,
        user_id=device.owner_user_id,
        correlation_id=job.correlation_id,
        reason=f"job:{job.id}:status:{payload.status}",
    )
    session.commit()
    return _to_diagnostic_job_read(job)
