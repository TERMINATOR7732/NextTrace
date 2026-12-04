"""Bounded output sanitization and secret redaction for diagnostic results."""

from __future__ import annotations

import json
from typing import Any

from nexttrace_agent.execution.models import ExecutionResult, SandboxOutcome
from nexttrace_agent.logging import redact_secrets


def redact_value(value: Any) -> Any:
    """Recursively redact secrets from structured diagnostic output."""
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, list):
        return [redact_value(item) for item in value]
    if isinstance(value, dict):
        return {str(k): redact_value(v) for k, v in value.items()}
    return value


def finalize_execution_result(
    outcome: SandboxOutcome,
    *,
    max_output_bytes: int,
) -> ExecutionResult:
    """Redact secrets and enforce strict byte limits on sandbox output."""
    sanitized_output = redact_value(outcome.output) if outcome.output is not None else None
    if sanitized_output is not None:
        encoded = json.dumps(sanitized_output).encode("utf-8")
        if len(encoded) > max_output_bytes:
            return ExecutionResult(
                status="failed",
                duration_ms=outcome.duration_ms,
                sandbox_provider=outcome.sandbox_provider,
                image_digest=outcome.image_digest,
                output=None,
                error_code="OUTPUT_LIMIT_EXCEEDED",
                error_message="Diagnostic output exceeded configured byte limit.",
            )

    sanitized_error = redact_secrets(outcome.error_message) if outcome.error_message else None
    return ExecutionResult(
        status=outcome.status,
        duration_ms=outcome.duration_ms,
        sandbox_provider=outcome.sandbox_provider,
        image_digest=outcome.image_digest,
        output=sanitized_output,
        error_code=outcome.error_code,
        error_message=sanitized_error,
    )
