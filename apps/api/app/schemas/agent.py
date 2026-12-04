"""Pydantic schemas for NextTrace Local Diagnostic Agent enrollment, heartbeat, and job protocol."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import AgentDeviceStatus, AgentJobStatus

ALLOWLISTED_M06_CAPABILITIES: frozenset[str] = frozenset(
    {
        "agent.health",
        "agent.version",
        "agent.platform_info",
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
    health_status: Literal["healthy", "degraded"] = "healthy"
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
    revoked_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class AgentRevokeResponse(BaseModel):
    """Confirmation of immediate device revocation."""

    device_id: uuid.UUID
    status: AgentDeviceStatus
    revoked_at: datetime


class AgentJobEnvelope(BaseModel):
    """Versioned M06 diagnostic job protocol envelope (no execution in M06)."""

    protocol_version: str
    job_id: uuid.UUID
    ticket_id: uuid.UUID
    organization_id: uuid.UUID
    issued_by_user_id: uuid.UUID
    capability_id: str
    status: AgentJobStatus
    correlation_id: str
    nonce: str
    expires_at: datetime
    created_at: datetime


class AgentNextJobResponse(BaseModel):
    """Response for GET /api/v1/agent/jobs/next."""

    protocol_version: str = "1.0"
    job: AgentJobEnvelope | None = None
