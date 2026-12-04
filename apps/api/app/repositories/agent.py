"""Repositories for diagnostic agent enrollment codes, devices, and tenant-scoped job envelopes."""

import uuid
from datetime import datetime

from sqlalchemy import select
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

    def get_enrollment_code_by_hash(self, code_hash: str) -> AgentEnrollmentCode | None:
        stmt = (
            select(AgentEnrollmentCode)
            .options(joinedload(AgentEnrollmentCode.created_by))
            .where(AgentEnrollmentCode.code_hash == code_hash)
        )
        return self._session.scalar(stmt)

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
        correlation_id: str,
        nonce: str,
        expires_at: datetime,
    ) -> DiagnosticAgentJob:
        tenant_id = self.require_tenant_id(tenant_context)
        job = DiagnosticAgentJob(
            organization_id=tenant_id,
            ticket_id=ticket_id,
            device_id=device_id,
            issued_by_user_id=issued_by_user_id,
            capability_id=capability_id,
            status=AgentJobStatus.PENDING.value,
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
                DiagnosticAgentJob.status == AgentJobStatus.PENDING.value,
            )
            .order_by(DiagnosticAgentJob.created_at.asc())
        )
        return list(self._session.scalars(stmt).all())
