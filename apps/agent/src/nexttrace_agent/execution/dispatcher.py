"""Job dispatcher coordinating local validation, sandbox selection, and result limits."""

from __future__ import annotations

import logging

from nexttrace_agent.execution.limits import build_sandbox_limits
from nexttrace_agent.execution.models import ExecutionResult, SandboxOutcome, SandboxRequest
from nexttrace_agent.execution.registry import (
    APPROVED_DIAGNOSTIC_IMAGE_REF,
    DIAGNOSTIC_TOOL_REGISTRY,
)
from nexttrace_agent.execution.result import finalize_execution_result
from nexttrace_agent.execution.sandbox.base import SandboxProvider
from nexttrace_agent.execution.sandbox.docker import DockerSandboxProvider
from nexttrace_agent.execution.validator import (
    ParameterValidationError,
    validate_diagnostic_parameters,
)
from nexttrace_agent.protocol import AgentJobEnvelope


class JobDispatcher:
    """Validates M07 diagnostic jobs and dispatches them strictly to an isolated SandboxProvider."""

    def __init__(
        self,
        sandbox: SandboxProvider | None = None,
        *,
        image_ref: str = APPROVED_DIAGNOSTIC_IMAGE_REF,
        logger: logging.Logger | None = None,
    ) -> None:
        self._logger = logger or logging.getLogger("nexttrace_agent")
        self._sandbox: SandboxProvider = sandbox or DockerSandboxProvider(logger=self._logger)
        self._image_ref = image_ref

    @property
    def sandbox(self) -> SandboxProvider:
        return self._sandbox

    def execute_job(self, job: AgentJobEnvelope) -> ExecutionResult:
        """Validate capability/parameters and run inside the configured SandboxProvider."""
        spec = DIAGNOSTIC_TOOL_REGISTRY.get(job.capability)
        if spec is None:
            return ExecutionResult(
                status="rejected",
                duration_ms=0,
                sandbox_provider=self._sandbox.provider_name,
                error_code="UNSUPPORTED_CAPABILITY",
                error_message=f"Capability '{job.capability}' is not allowlisted locally.",
            )

        try:
            clean_params = validate_diagnostic_parameters(
                spec,
                job.parameters,
                target_policy=job.target_policy,
            )
        except ParameterValidationError as exc:
            return ExecutionResult(
                status="rejected",
                duration_ms=0,
                sandbox_provider=self._sandbox.provider_name,
                error_code="INVALID_PARAMETERS",
                error_message=str(exc),
            )

        limits = build_sandbox_limits(
            spec,
            requested_timeout_seconds=job.timeout_seconds,
            requested_output_limit_bytes=job.output_limit_bytes,
        )
        request = SandboxRequest(
            job_id=job.job_id,
            correlation_id=job.correlation_id,
            capability_id=spec.capability_id,
            image_ref=self._image_ref,
            fixed_entrypoint=spec.fixed_entrypoint,
            validated_parameters=clean_params,
            requires_network=spec.requires_network,
            limits=limits,
        )

        # Fail closed: never fall back to host execution if sandbox is unavailable.
        if not self._sandbox.is_available():
            outcome = SandboxOutcome(
                status="sandbox_unavailable",
                sandbox_provider=self._sandbox.provider_name,
                image_digest=None,
                duration_ms=0,
                error_code="SANDBOX_UNAVAILABLE",
                error_message="Required container sandbox is unavailable; refusing host execution.",
            )
            return finalize_execution_result(outcome, max_output_bytes=limits.max_output_bytes)

        outcome = self._sandbox.run_isolated(request)
        if outcome.cleanup_failed:
            self._logger.error(
                "Sandbox cleanup failed for job %s (provider=%s).",
                job.job_id,
                outcome.sandbox_provider,
            )
        return finalize_execution_result(outcome, max_output_bytes=limits.max_output_bytes)
