"""Pydantic schemas for NextTrace Local Diagnostic Agent enrollment, heartbeat, and job protocol."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import AgentDeviceStatus, AgentJobStatus

ALLOWLISTED_M06_CAPABILITIES: frozenset[str] = frozenset(
    {
        "agent.health",
        "agent.version",
        "agent.platform_info",
        "diagnostic.http_health_check",
        "diagnostic.dns_lookup",
        "diagnostic.tls_certificate_inspect",
        "diagnostic.log_pattern_analysis",
    }
)

_FORBIDDEN_CAPABILITY_CHARS = frozenset(
    {" ", ";", "&", "|", "`", "$", "(", ")", "<", ">", "\\", "/"}
)


def _clean_short_str(value: str, *, field_name: str, min_length: int = 1) -> str:
    if "\x00" in value:
        raise ValueError(f"{field_name} contains invalid control characters.")
    cleaned = value.strip()
    if len(cleaned) < min_length:
        raise ValueError(f"{field_name} must be at least {min_length} characters.")
    return cleaned


def _validate_capability_list(values: list[str]) -> list[str]:
    if len(values) > 32:
        raise ValueError("capabilities list exceeds maximum size.")
    cleaned: list[str] = []
    for item in values:
        cap = item.strip()
        if not cap or len(cap) > 80 or any(ch in _FORBIDDEN_CAPABILITY_CHARS for ch in cap):
            raise ValueError(f"Invalid capability identifier: {item!r}")
        if cap not in ALLOWLISTED_M06_CAPABILITIES:
            raise ValueError(f"Capability is not allowlisted in M06: {item!r}")
        if cap not in cleaned:
            cleaned.append(cap)
    return cleaned


class AgentEnrollmentCodeCreateRequest(BaseModel):
    """Internal engineer/admin request to generate a single-use agent pairing code."""

    model_config = ConfigDict(extra="forbid")

    device_name_hint: str | None = Field(default=None, max_length=120)
    expires_in_minutes: int = Field(default=15, ge=5, le=60)

    @field_validator("device_name_hint")
    @classmethod
    def _validate_hint(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None


class AgentEnrollmentCodeCreateResponse(BaseModel):
    """One-time response containing a short-lived pairing code (never stored raw)."""

    code_id: uuid.UUID
    enrollment_code: str
    device_name_hint: str | None = None
    expires_at: datetime


class AgentEnrollRequest(BaseModel):
    """Agent enrollment payload exchanging a single-use pairing code for device credentials."""

    model_config = ConfigDict(extra="forbid")

    enrollment_code: str = Field(..., min_length=8, max_length=128)
    device_id: uuid.UUID | None = None
    device_name: str = Field(..., min_length=2, max_length=120)
    agent_version: str = Field(..., min_length=1, max_length=40)
    os_family: str = Field(..., min_length=1, max_length=40)
    os_version: str = Field(..., min_length=1, max_length=120)
    capabilities: list[str] = Field(default_factory=list)

    @field_validator("enrollment_code")
    @classmethod
    def _clean_code(cls, value: str) -> str:
        return _clean_short_str(value, field_name="enrollment_code", min_length=8)

    @field_validator("device_name")
    @classmethod
    def _clean_device_name(cls, value: str) -> str:
        return _clean_short_str(value, field_name="device_name", min_length=2)

    @field_validator("capabilities")
    @classmethod
    def _clean_caps(cls, value: list[str]) -> list[str]:
        return _validate_capability_list(value)


class AgentEnrollResponse(BaseModel):
    """Issued once upon successful agent enrollment."""

    device_id: uuid.UUID
    device_token: str
    device_name: str
    owner_display_name: str
    heartbeat_interval_seconds: int


class AgentHeartbeatRequest(BaseModel):
    """Bounded agent heartbeat payload (device identity derived strictly from Bearer token)."""

    model_config = ConfigDict(extra="forbid")

    agent_version: str = Field(..., min_length=1, max_length=40)
    os_family: str = Field(..., min_length=1, max_length=40)
    os_version: str = Field(..., min_length=1, max_length=120)
    health_status: Literal["healthy", "degraded", "error"] = "healthy"
    capabilities: list[str] = Field(default_factory=list)

    @field_validator("capabilities")
    @classmethod
    def _clean_caps(cls, value: list[str]) -> list[str]:
        return _validate_capability_list(value)


class AgentHeartbeatResponse(BaseModel):
    """Server-authoritative heartbeat acknowledgement."""

    device_id: uuid.UUID
    status: AgentDeviceStatus
    last_seen_at: datetime
    heartbeat_interval_seconds: int


class AgentDeviceRead(BaseModel):
    """Internal registry representation of an enrolled diagnostic agent device."""

    id: uuid.UUID
    owner_user_id: uuid.UUID
    owner_display_name: str
    device_name: str
    status: AgentDeviceStatus
    agent_version: str
    os_family: str
    os_version: str
    capabilities: list[str]
    health_status: str
    last_seen_at: datetime | None = None
    is_stale: bool
    credential_rotated_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


AgentEnrollmentCodeStatus = Literal["pending", "used", "expired", "revoked"]


class AgentEnrollmentCodeRead(BaseModel):
    """Internal non-secret status view of an issued single-use pairing code."""

    id: uuid.UUID
    created_by_user_id: uuid.UUID
    created_by_display_name: str
    device_name_hint: str | None = None
    status: AgentEnrollmentCodeStatus
    used_by_device_id: uuid.UUID | None = None
    expires_at: datetime
    used_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime


class AgentEnrollmentCodeRevokeResponse(BaseModel):
    """Confirmation of manual pairing code revocation prior to use."""

    code_id: uuid.UUID
    status: Literal["revoked"]
    revoked_at: datetime


class AgentCredentialRotateResponse(BaseModel):
    """Issued once when an active enrolled agent rotates its Bearer credential."""

    device_id: uuid.UUID
    device_token: str
    rotated_at: datetime
    heartbeat_interval_seconds: int


class AgentInstallerMetadataRead(BaseModel):
    """Verified metadata for optional server-hosted Windows diagnostic agent installer."""

    available: bool
    filename: str | None = None
    version: str | None = None
    sha256: str | None = None
    size_bytes: int | None = None
    platform: str = "windows-x64"
    signed: bool = False
    min_os: str = "Windows 10 / 11 (x64, per-user non-admin)"
    reason: str | None = None


class AgentRevokeResponse(BaseModel):
    """Confirmation of immediate device revocation."""

    device_id: uuid.UUID
    status: AgentDeviceStatus
    revoked_at: datetime


class AgentJobEnvelope(BaseModel):
    """Versioned diagnostic job protocol envelope."""

    protocol_version: str
    job_id: uuid.UUID
    ticket_id: uuid.UUID
    organization_id: uuid.UUID
    issued_by_user_id: uuid.UUID
    capability_id: str
    capability_version: str = "1.0.0"
    status: AgentJobStatus
    correlation_id: str
    nonce: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    target_policy: dict[str, Any] | None = None
    timeout_seconds: int = 10
    output_limit_bytes: int = 32768
    requires_sandbox: bool = True
    expires_at: datetime
    created_at: datetime


class AgentNextJobResponse(BaseModel):
    """Response for GET /api/v1/agent/jobs/next."""

    protocol_version: str = "1.0"
    job: AgentJobEnvelope | None = None


class DiagnosticCapabilityRead(BaseModel):
    """Metadata describing an approved M07 diagnostic tool."""

    capability_id: str
    version: str
    name: str
    description: str
    risk_classification: Literal["low", "medium"]
    required_permission: str
    timeout_seconds: int
    output_limit_bytes: int
    requires_sandbox: bool
    requires_network: bool


class DiagnosticJobCreateRequest(BaseModel):
    """Internal PSE request to queue a sandboxed diagnostic job for a ticket."""

    model_config = ConfigDict(extra="forbid")

    device_id: uuid.UUID
    capability_id: str = Field(..., min_length=3, max_length=80)
    parameters: dict[str, Any] = Field(default_factory=dict)
    expires_in_minutes: int = Field(default=5, ge=1, le=15)


class DiagnosticJobRead(BaseModel):
    """Internal ticket-workspace view of a diagnostic job and its sanitized result."""

    id: uuid.UUID
    organization_id: uuid.UUID
    ticket_id: uuid.UUID
    device_id: uuid.UUID
    device_name: str
    issued_by_user_id: uuid.UUID
    issued_by_display_name: str
    capability_id: str
    capability_version: str
    status: AgentJobStatus
    correlation_id: str
    parameters: dict[str, Any]
    result: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    evidence_id: uuid.UUID | None = None
    sandbox_provider: str | None = None
    image_digest: str | None = None
    duration_ms: int | None = None
    claimed_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    expires_at: datetime
    created_at: datetime


class AgentJobStatusUpdateRequest(BaseModel):
    """Agent-reported progress transition (VALIDATING / RUNNING)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["validating", "running"]
    sandbox_provider: str | None = Field(default=None, max_length=64)
    image_digest: str | None = Field(default=None, max_length=128)


class AgentJobResultSubmitRequest(BaseModel):
    """Agent-reported terminal outcome and sanitized diagnostic output."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["succeeded", "failed", "rejected", "timed_out", "sandbox_unavailable"]
    duration_ms: int = Field(..., ge=0, le=600_000)
    sandbox_provider: str | None = Field(default=None, max_length=64)
    image_digest: str | None = Field(default=None, max_length=128)
    output: dict[str, Any] | None = None
    error_code: str | None = Field(default=None, max_length=64)
    error_message: str | None = Field(default=None, max_length=500)
