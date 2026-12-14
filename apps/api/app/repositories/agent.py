"""Repositories for diagnostic agent enrollment codes, devices, and tenant-scoped job envelopes."""

import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.models.agent import (
    AgentEnrollmentCode,
    DiagnosticAgentDevice,
    DiagnosticAgentJob,
)
from app.models.enums import AgentDeviceStatus, AgentJobStatus
from app.repositories.tenancy import TenantScopedRepository
from app.tenancy.models import TenantContext


class AgentRepository:
    """Persistence operations for internal diagnostic agent devices and pairing codes."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_enrollment_code(
        self,
        *,
        created_by_user_id: uuid.UUID,
        code_hash: str,
        device_name_hint: str | None,
        expires_at: datetime,
    ) -> AgentEnrollmentCode:
        record = AgentEnrollmentCode(
            created_by_user_id=created_by_user_id,
            code_hash=code_hash,
            device_name_hint=device_name_hint,
            expires_at=expires_at,
        )
        self._session.add(record)
        self._session.flush()
        return record

    def get_enrollment_code_by_hash(
        self,
        code_hash: str,
        *,
        for_update: bool = False,
    ) -> AgentEnrollmentCode | None:
        stmt = select(AgentEnrollmentCode).where(AgentEnrollmentCode.code_hash == code_hash)
        if for_update and self._session.get_bind().dialect.name == "postgresql":
            stmt = stmt.with_for_update()
        else:
            stmt = stmt.options(joinedload(AgentEnrollmentCode.created_by))
        return self._session.scalar(stmt)

    def get_enrollment_code_by_id(self, code_id: uuid.UUID) -> AgentEnrollmentCode | None:
        stmt = (
            select(AgentEnrollmentCode)
            .options(joinedload(AgentEnrollmentCode.created_by))
            .where(AgentEnrollmentCode.id == code_id)
        )
        return self._session.scalar(stmt)

    def list_enrollment_codes(
        self,
        *,
        created_by_user_id: uuid.UUID | None = None,
        limit: int = 50,
    ) -> list[AgentEnrollmentCode]:
        stmt = select(AgentEnrollmentCode).options(joinedload(AgentEnrollmentCode.created_by))
        if created_by_user_id is not None:
            stmt = stmt.where(AgentEnrollmentCode.created_by_user_id == created_by_user_id)
        stmt = stmt.order_by(AgentEnrollmentCode.created_at.desc()).limit(limit)
        return list(self._session.scalars(stmt).all())

    def create_device(
        self,
        *,
        device_id: uuid.UUID | None,
        owner_user_id: uuid.UUID,
        device_name: str,
        credential_hash: str,
        agent_version: str,
        os_family: str,
        os_version: str,
        capabilities: list[str],
    ) -> DiagnosticAgentDevice:
        device = DiagnosticAgentDevice(
            id=device_id or uuid.uuid4(),
            owner_user_id=owner_user_id,
            device_name=device_name,
            credential_hash=credential_hash,
            status=AgentDeviceStatus.ACTIVE.value,
            agent_version=agent_version,
            os_family=os_family,
            os_version=os_version,
            capabilities_json=capabilities,
            health_status="healthy",
        )
        self._session.add(device)
        self._session.flush()
        return device

    def get_device_by_id(self, device_id: uuid.UUID) -> DiagnosticAgentDevice | None:
        stmt = (
            select(DiagnosticAgentDevice)
            .options(joinedload(DiagnosticAgentDevice.owner))
            .where(DiagnosticAgentDevice.id == device_id)
        )
        return self._session.scalar(stmt)

    def get_device_by_credential_hash(self, credential_hash: str) -> DiagnosticAgentDevice | None:
        stmt = (
            select(DiagnosticAgentDevice)
            .options(joinedload(DiagnosticAgentDevice.owner))
            .where(DiagnosticAgentDevice.credential_hash == credential_hash)
        )
        return self._session.scalar(stmt)

    def list_devices(
        self,
        *,
        owner_user_id: uuid.UUID | None = None,
    ) -> list[DiagnosticAgentDevice]:
        stmt = select(DiagnosticAgentDevice).options(
            joinedload(DiagnosticAgentDevice.owner)
        )
        if owner_user_id is not None:
            stmt = stmt.where(DiagnosticAgentDevice.owner_user_id == owner_user_id)
        stmt = stmt.order_by(DiagnosticAgentDevice.created_at.desc())
        return list(self._session.scalars(stmt).all())


class AgentJobRepository(TenantScopedRepository):
    """Explicitly tenant-scoped repository for diagnostic job protocol envelopes."""

    def create_job(
        self,
        tenant_context: TenantContext,
        *,
        ticket_id: uuid.UUID,
        device_id: uuid.UUID,
        issued_by_user_id: uuid.UUID,
        capability_id: str,
        capability_version: str = "1.0.0",
        parameters_json: dict[str, object] | None = None,
        target_policy_json: dict[str, object] | None = None,
        correlation_id: str,
        nonce: str,
        expires_at: datetime,
        status: str = AgentJobStatus.QUEUED.value,
    ) -> DiagnosticAgentJob:
        tenant_id = self.require_tenant_id(tenant_context)
        job = DiagnosticAgentJob(
            organization_id=tenant_id,
            ticket_id=ticket_id,
            device_id=device_id,
            issued_by_user_id=issued_by_user_id,
            capability_id=capability_id,
            capability_version=capability_version,
            parameters_json=parameters_json or {},
            target_policy_json=target_policy_json,
            status=status,
            protocol_version="1.0",
            correlation_id=correlation_id,
            nonce=nonce,
            expires_at=expires_at,
        )
        self._session.add(job)
        self._session.flush()
        return job

    def list_pending_for_device_in_tenant(
        self,
        tenant_context: TenantContext,
        *,
        device_id: uuid.UUID,
    ) -> list[DiagnosticAgentJob]:
        tenant_id = self.require_tenant_id(tenant_context)
        stmt = (
            select(DiagnosticAgentJob)
            .where(
                DiagnosticAgentJob.organization_id == tenant_id,
                DiagnosticAgentJob.device_id == device_id,
                DiagnosticAgentJob.status.in_(
                    [AgentJobStatus.PENDING.value, AgentJobStatus.QUEUED.value]
                ),
            )
            .order_by(DiagnosticAgentJob.created_at.asc())
        )
        return list(self._session.scalars(stmt).all())

    def atomic_claim_job(
        self,
        tenant_context: TenantContext,
        *,
        job_id: uuid.UUID,
        device_id: uuid.UUID,
        now: datetime,
    ) -> bool:
        tenant_id = self.require_tenant_id(tenant_context)
        stmt = (
            update(DiagnosticAgentJob)
            .where(
                DiagnosticAgentJob.id == job_id,
                DiagnosticAgentJob.organization_id == tenant_id,
                DiagnosticAgentJob.device_id == device_id,
                DiagnosticAgentJob.status.in_(
                    [AgentJobStatus.QUEUED.value, AgentJobStatus.PENDING.value]
                ),
                DiagnosticAgentJob.expires_at > now,
            )
            .values(
                status=AgentJobStatus.CLAIMED.value,
                claimed_at=now,
            )
            .execution_options(synchronize_session=False)
        )
        result = self._session.execute(stmt)
        self._session.flush()
        return getattr(result, "rowcount", 0) == 1

    def list_for_ticket_in_tenant(
        self,
        tenant_context: TenantContext,
        *,
        ticket_id: uuid.UUID,
    ) -> list[DiagnosticAgentJob]:
        tenant_id = self.require_tenant_id(tenant_context)
        stmt = (
            select(DiagnosticAgentJob)
            .options(
                joinedload(DiagnosticAgentJob.device),
                joinedload(DiagnosticAgentJob.issued_by),
            )
            .where(
                DiagnosticAgentJob.organization_id == tenant_id,
                DiagnosticAgentJob.ticket_id == ticket_id,
            )
            .order_by(DiagnosticAgentJob.created_at.desc())
        )
        return list(self._session.scalars(stmt).all())

    def get_by_id_in_tenant(
        self,
        tenant_context: TenantContext,
        *,
        job_id: uuid.UUID,
    ) -> DiagnosticAgentJob | None:
        tenant_id = self.require_tenant_id(tenant_context)
        stmt = (
            select(DiagnosticAgentJob)
            .options(
                joinedload(DiagnosticAgentJob.device),
                joinedload(DiagnosticAgentJob.issued_by),
            )
            .where(
                DiagnosticAgentJob.organization_id == tenant_id,
                DiagnosticAgentJob.id == job_id,
            )
        )
        return self._session.scalar(stmt)

    def get_by_id_raw(self, job_id: uuid.UUID) -> DiagnosticAgentJob | None:
        stmt = (
            select(DiagnosticAgentJob)
            .options(
                joinedload(DiagnosticAgentJob.device),
                joinedload(DiagnosticAgentJob.issued_by),
            )
            .where(DiagnosticAgentJob.id == job_id)
        )
        return self._session.scalar(stmt)
