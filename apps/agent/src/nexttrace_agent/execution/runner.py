"""Job execution runner reporting status transitions and results to NextTrace API."""

from __future__ import annotations

import logging

from nexttrace_agent.execution.dispatcher import JobDispatcher
from nexttrace_agent.execution.models import ExecutionResult
from nexttrace_agent.protocol import AgentJobEnvelope
from nexttrace_agent.transport import AgentHttpTransport


def run_and_report_job(
    job: AgentJobEnvelope,
    *,
    dispatcher: JobDispatcher,
    transport: AgentHttpTransport,
    bearer_token: str,
    logger: logging.Logger | None = None,
) -> ExecutionResult:
    """Report VALIDATING -> RUNNING -> terminal result for a claimed diagnostic job."""
    log = logger or logging.getLogger("nexttrace_agent")
    sandbox_name = dispatcher.sandbox.provider_name

    transport.request_json(
        "POST",
        f"/api/v1/agent/jobs/{job.job_id}/status",
        payload={"status": "validating", "sandbox_provider": sandbox_name},
        bearer_token=bearer_token,
        retryable=False,
    )
    transport.request_json(
        "POST",
        f"/api/v1/agent/jobs/{job.job_id}/status",
        payload={"status": "running", "sandbox_provider": sandbox_name},
        bearer_token=bearer_token,
        retryable=False,
    )

    result = dispatcher.execute_job(job)
    transport.request_json(
        "POST",
        f"/api/v1/agent/jobs/{job.job_id}/result",
        payload={
            "status": result.status,
            "duration_ms": result.duration_ms,
            "sandbox_provider": result.sandbox_provider,
            "image_digest": result.image_digest,
            "output": result.output,
            "error_code": result.error_code,
            "error_message": result.error_message,
        },
        bearer_token=bearer_token,
        retryable=True,
    )
    log.info(
        "Submitted diagnostic job %s result (status=%s, duration_ms=%s).",
        job.job_id,
        result.status,
        result.duration_ms,
    )
    return result
