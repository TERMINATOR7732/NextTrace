"""Safe job protocol validation for M06 (no command execution)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from nexttrace_agent import __protocol_version__
from nexttrace_agent.capabilities import UnsupportedCapabilityError, is_capability_allowed

_DISALLOWED_COMMAND_KEYS: frozenset[str] = frozenset(
    {
        "command",
        "cmd",
        "shell",
        "script",
        "powershell",
        "bash",
        "args",
        "argv",
        "executable",
        "entrypoint",
        "image",
        "eval",
        "exec",
    }
)


class ProtocolValidationError(ValueError):
    """Raised when a server job envelope is malformed, expired, or unsafe."""


@dataclass(frozen=True, slots=True)
class AgentJobEnvelope:
    """Validated diagnostic job envelope received from /api/v1/agent/jobs/next."""

    job_id: str
    protocol_version: str
    capability: str
    status: str
    expires_at: datetime
    payload: dict[str, Any]
    correlation_id: str = ""
    parameters: dict[str, Any] = field(default_factory=dict)
    target_policy: dict[str, Any] | None = None
    timeout_seconds: int = 10
    output_limit_bytes: int = 32_768
    requires_sandbox: bool = True


def _parse_iso_datetime(value: str) -> datetime:
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _contains_disallowed_command_fields(payload: Any) -> bool:
    if isinstance(payload, dict):
        for key, val in payload.items():
            if str(key).lower() in _DISALLOWED_COMMAND_KEYS:
                return True
            if _contains_disallowed_command_fields(val):
                return True
    elif isinstance(payload, list):
        return any(_contains_disallowed_command_fields(item) for item in payload)
    return False


def parse_and_validate_job_envelope(
    data: dict[str, Any],
    *,
    now: datetime | None = None,
) -> AgentJobEnvelope | None:
    """Validate `/api/v1/agent/jobs/next` response and enforce M06 safety boundaries."""
    if not isinstance(data, dict):
        raise ProtocolValidationError("Job response must be a JSON object.")

    protocol_version = data.get("protocol_version")
    if protocol_version != __protocol_version__:
        raise ProtocolValidationError(f"Unsupported protocol version: {protocol_version!r}")

    raw_job = data.get("job")
    if raw_job is None:
        return None
    if not isinstance(raw_job, dict):
        raise ProtocolValidationError("Job envelope must be an object or null.")

    job_id = raw_job.get("job_id")
    capability = raw_job.get("capability_id") or raw_job.get("capability")
    status = raw_job.get("status")
    expires_at_raw = raw_job.get("expires_at")
    payload = raw_job.get("payload", {})
    job_protocol = raw_job.get("protocol_version", protocol_version)

    if not isinstance(job_id, str) or not job_id.strip():
        raise ProtocolValidationError("Job envelope missing valid job_id.")
    if job_protocol != __protocol_version__:
        raise ProtocolValidationError(f"Unsupported job protocol version: {job_protocol!r}")
    if not isinstance(capability, str) or not is_capability_allowed(capability):
        raise UnsupportedCapabilityError(
            f"Rejected unknown or disallowed capability: {capability!r}"
        )
    if not isinstance(status, str) or status not in {"pending", "delivered", "queued", "claimed"}:
        raise ProtocolValidationError(f"Unexpected job status: {status!r}")
    if not isinstance(expires_at_raw, str):
        raise ProtocolValidationError("Job envelope missing expires_at timestamp.")
    expires_at = _parse_iso_datetime(expires_at_raw)
    current_time = now or datetime.now(UTC)
    if expires_at <= current_time:
        raise ProtocolValidationError("Job envelope is already expired.")
    if not isinstance(payload, dict):
        raise ProtocolValidationError("Job payload must be a JSON object.")
    parameters = raw_job.get("parameters", {})
    if not isinstance(parameters, dict):
        raise ProtocolValidationError("Job parameters must be a JSON object.")
    if _contains_disallowed_command_fields(payload) or _contains_disallowed_command_fields(
        parameters
    ):
        raise ProtocolValidationError(
            "Job payload contains disallowed command/shell execution fields."
        )

    target_policy = raw_job.get("target_policy")
    if target_policy is not None and not isinstance(target_policy, dict):
        raise ProtocolValidationError("target_policy must be a JSON object or null.")

    timeout_seconds = raw_job.get("timeout_seconds", 10)
    output_limit_bytes = raw_job.get("output_limit_bytes", 32_768)
    requires_sandbox = bool(raw_job.get("requires_sandbox", True))
    correlation_id = str(raw_job.get("correlation_id", ""))

    return AgentJobEnvelope(
        job_id=job_id,
        protocol_version=__protocol_version__,
        capability=capability,
        status=status,
        expires_at=expires_at,
        payload=payload,
        correlation_id=correlation_id,
        parameters=parameters,
        target_policy=target_policy,
        timeout_seconds=int(timeout_seconds),
        output_limit_bytes=int(output_limit_bytes),
        requires_sandbox=requires_sandbox,
    )


def handle_validated_job(job: AgentJobEnvelope) -> dict[str, Any]:
    """M06 foundation boundary: validate jobs only; never execute diagnostic commands."""
    return {
        "job_id": job.job_id,
        "capability": job.capability,
        "accepted": False,
        "reason": "M06 foundation validates protocol envelopes without executing commands.",
    }
