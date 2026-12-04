"""Execution models for the NextTrace local diagnostic agent (M07)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

ExecutionStatus = Literal[
    "succeeded",
    "failed",
    "rejected",
    "timed_out",
    "sandbox_unavailable",
]


@dataclass(frozen=True, slots=True)
class SandboxLimits:
    """Hard resource and isolation limits enforced on diagnostic containers."""

    timeout_seconds: int = 10
    max_output_bytes: int = 32_768
    memory_bytes: int = 134_217_728  # 128 MiB
    nano_cpus: int = 500_000_000  # 0.5 vCPU
    pids_limit: int = 32
    tmpfs_size_bytes: int = 16_777_216  # 16 MiB
    user: str = "65532:65532"


@dataclass(frozen=True, slots=True)
class DiagnosticToolSpec:
    """Local allowlist specification for a predefined M07 diagnostic capability."""

    capability_id: str
    version: str
    name: str
    description: str
    timeout_seconds: int
    output_limit_bytes: int
    requires_sandbox: bool
    requires_network: bool
    fixed_entrypoint: tuple[str, ...]
    risk_classification: Literal["low", "medium"] = "low"


@dataclass(frozen=True, slots=True)
class SandboxRequest:
    """Immutable specification passed to a SandboxProvider."""

    job_id: str
    correlation_id: str
    capability_id: str
    image_ref: str
    fixed_entrypoint: tuple[str, ...]
    validated_parameters: dict[str, Any]
    requires_network: bool
    limits: SandboxLimits


@dataclass(frozen=True, slots=True)
class SandboxOutcome:
    """Raw bounded outcome returned by a SandboxProvider."""

    status: ExecutionStatus
    sandbox_provider: str
    image_digest: str | None
    duration_ms: int
    output: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    cleanup_failed: bool = False


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    """Final sanitized result submitted to POST /api/v1/agent/jobs/{job_id}/result."""

    status: ExecutionStatus
    duration_ms: int
    sandbox_provider: str
    image_digest: str | None = None
    output: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    extra_metadata: dict[str, Any] = field(default_factory=dict)
