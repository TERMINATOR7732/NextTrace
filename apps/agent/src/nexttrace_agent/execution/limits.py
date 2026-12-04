"""Resource limit helpers for sandboxed diagnostic execution."""

from __future__ import annotations

from nexttrace_agent.execution.models import DiagnosticToolSpec, SandboxLimits

DEFAULT_MEMORY_BYTES = 134_217_728  # 128 MiB
DEFAULT_NANO_CPUS = 500_000_000  # 0.5 vCPU
DEFAULT_PIDS_LIMIT = 32
DEFAULT_TMPFS_BYTES = 16_777_216  # 16 MiB


def build_sandbox_limits(
    spec: DiagnosticToolSpec,
    *,
    requested_timeout_seconds: int | None = None,
    requested_output_limit_bytes: int | None = None,
) -> SandboxLimits:
    """Clamp requested job limits to the local tool specification ceilings."""
    timeout = spec.timeout_seconds
    if requested_timeout_seconds is not None and requested_timeout_seconds > 0:
        timeout = min(timeout, requested_timeout_seconds)

    output_limit = spec.output_limit_bytes
    if requested_output_limit_bytes is not None and requested_output_limit_bytes > 0:
        output_limit = min(output_limit, requested_output_limit_bytes)

    return SandboxLimits(
        timeout_seconds=timeout,
        max_output_bytes=output_limit,
        memory_bytes=DEFAULT_MEMORY_BYTES,
        nano_cpus=DEFAULT_NANO_CPUS,
        pids_limit=DEFAULT_PIDS_LIMIT,
        tmpfs_size_bytes=DEFAULT_TMPFS_BYTES,
    )
