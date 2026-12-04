"""Unit and mocked-sandbox tests for M07 diagnostic execution, Docker sandbox, and tools."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from nexttrace_agent.config import AgentConfig
from nexttrace_agent.diagnostics.http_health import resolve_and_verify_public_target
from nexttrace_agent.diagnostics.log_analyze import run_log_pattern_analysis
from nexttrace_agent.execution.dispatcher import JobDispatcher
from nexttrace_agent.execution.models import SandboxOutcome, SandboxRequest
from nexttrace_agent.execution.registry import (
    APPROVED_DIAGNOSTIC_IMAGE_REF,
    DIAGNOSTIC_TOOL_REGISTRY,
    is_approved_image_ref,
)
from nexttrace_agent.execution.sandbox.docker import (
    DockerSandboxProvider,
    DockerTransportError,
    build_container_create_payload,
)
from nexttrace_agent.execution.sandbox.unavailable import UnavailableSandboxProvider
from nexttrace_agent.execution.validator import (
    ParameterValidationError,
    validate_diagnostic_parameters,
)
from nexttrace_agent.protocol import (
    AgentJobEnvelope,
    ProtocolValidationError,
    parse_and_validate_job_envelope,
)
from nexttrace_agent.runtime import AgentRuntime
from nexttrace_agent.transport import AgentHttpTransport, HttpResponse


def test_image_digest_allowlist_enforces_immutable_sha256() -> None:
    assert is_approved_image_ref(APPROVED_DIAGNOSTIC_IMAGE_REF) is True
    assert (
        is_approved_image_ref("ghcr.io/terminator7732/nexttrace-diagnostic-runner:latest")
        is False
    )
    assert is_approved_image_ref("python:3.12-slim") is False
    assert (
        is_approved_image_ref(
            "ghcr.io/terminator7732/nexttrace-diagnostic-runner@sha256:" + "0" * 64
        )
        is False
    )


def test_parameter_validation_and_target_security() -> None:
    http_spec = DIAGNOSTIC_TOOL_REGISTRY["diagnostic.http_health_check"]
    valid = validate_diagnostic_parameters(
        http_spec,
        {"url": "https://api.example.com/health", "method": "HEAD"},
    )
    assert valid == {"url": "https://api.example.com/health", "method": "HEAD"}

    for bad_params in (
        {"url": "http://api.example.com/health"},
        {"url": "https://user:pass@api.example.com/health"},
        {"url": "https://127.0.0.1/health"},
        {"url": "https://169.254.169.254/latest/meta-data"},
        {"url": "https://192.168.1.10/health"},
        {"url": "https://api.example.com/health", "command": "whoami"},
        {"url": "https://api.example.com/health", "image": "alpine:latest"},
    ):
        with pytest.raises(ParameterValidationError):
            validate_diagnostic_parameters(http_spec, bad_params)

    # DNS rebinding protection rejects private resolved IPs
    with (
        patch(
            "nexttrace_agent.diagnostics.http_health.socket.getaddrinfo",
            return_value=[(2, 1, 6, "", ("127.0.0.1", 443))],
        ),
        pytest.raises(ValueError, match="non-public IP"),
    ):
        resolve_and_verify_public_target("evil-rebind.example", 443)


def test_log_pattern_analysis_redacts_secrets_and_uses_predefined_rules() -> None:
    result = run_log_pattern_analysis(
        log_excerpt=(
            "INFO ok\n"
            "ERROR 502 upstream timed out Authorization: Bearer ntda_secret_token_999\n"
            "WARN 401 unauthorized for user\n"
        ),
        rule_set="all",
    )
    assert result["total_matches"] >= 3
    serialized = json.dumps(result)
    assert "ntda_secret_token_999" not in serialized
    assert "[REDACTED]" in serialized


def test_unavailable_sandbox_fails_closed_without_host_execution() -> None:
    dispatcher = JobDispatcher(sandbox=UnavailableSandboxProvider("Docker absent"))
    job = AgentJobEnvelope(
        job_id="job-1",
        protocol_version="1.0",
        capability="diagnostic.log_pattern_analysis",
        status="claimed",
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
        payload={},
        parameters={"log_excerpt": "502 error", "rule_set": "all"},
    )
    res = dispatcher.execute_job(job)
    assert res.status == "sandbox_unavailable"
    assert res.error_code == "SANDBOX_UNAVAILABLE"
    assert res.output is None


def test_docker_sandbox_security_config_missing_image_timeout_and_cleanup(
    caplog: pytest.LogCaptureFixture,
) -> None:
    spec = DIAGNOSTIC_TOOL_REGISTRY["diagnostic.log_pattern_analysis"]
    req = SandboxRequest(
        job_id="job-doc-1",
        correlation_id="corr-1",
        capability_id=spec.capability_id,
        image_ref=APPROVED_DIAGNOSTIC_IMAGE_REF,
        fixed_entrypoint=spec.fixed_entrypoint,
        validated_parameters={"log_excerpt": "502", "rule_set": "all"},
        requires_network=False,
        limits=JobDispatcher().sandbox and __import__(
            "nexttrace_agent.execution.limits", fromlist=["build_sandbox_limits"]
        ).build_sandbox_limits(spec),
    )
    payload = build_container_create_payload(req)
    host_cfg = payload["HostConfig"]
    assert host_cfg["ReadonlyRootfs"] is True
    assert host_cfg["CapDrop"] == ["ALL"]
    assert host_cfg["SecurityOpt"] == ["no-new-privileges:true"]
    assert host_cfg["Privileged"] is False
    assert host_cfg["NetworkMode"] == "none"
    assert host_cfg["Binds"] == []
    assert host_cfg["Mounts"] == []
    assert host_cfg["Devices"] == []
    assert payload["User"] == "65532:65532"
    assert payload["Env"] == []

    # 1. Missing local image -> SANDBOX_IMAGE_MISSING (no auto-pull)
    class _MissingImageTransport:
        def request(self, method: str, path: str, **_kwargs: Any) -> tuple[int, bytes]:
            if path == "/_ping":
                return 200, b"OK"
            if path.startswith("/images/"):
                return 404, b""
            raise AssertionError(f"Unexpected call {method} {path}")

    provider_missing = DockerSandboxProvider(transport=_MissingImageTransport())
    missing_outcome = provider_missing.run_isolated(req)
    assert missing_outcome.status == "sandbox_unavailable"
    assert missing_outcome.error_code == "SANDBOX_IMAGE_MISSING"

    # 2. Timeout -> kills container + removes container + logs cleanup failure if DELETE fails
    class _TimeoutTransport:
        def __init__(self) -> None:
            self.killed = False
            self.deleted = False

        def request(self, method: str, path: str, **_kwargs: Any) -> tuple[int, bytes]:
            if path == "/_ping":
                return 200, b"OK"
            if path.startswith("/images/"):
                return 200, b"{}"
            if path == "/containers/create":
                return 201, b'{"Id":"cid-123"}'
            if path == "/containers/cid-123/start":
                return 204, b""
            if path == "/containers/cid-123/wait":
                raise DockerTransportError("timed out")
            if path == "/containers/cid-123/kill":
                self.killed = True
                return 204, b""
            if path == "/containers/cid-123?force=1&v=1":
                self.deleted = True
                return 500, b"rm failed"
            return 200, b""

    timeout_transport = _TimeoutTransport()
    logger = logging.getLogger("nexttrace_agent_cleanup_test")
    provider_timeout = DockerSandboxProvider(transport=timeout_transport, logger=logger)
    with caplog.at_level(logging.ERROR, logger="nexttrace_agent_cleanup_test"):
        timeout_outcome = provider_timeout.run_isolated(req)
    assert timeout_outcome.status == "timed_out"
    assert timeout_transport.killed is True
    assert timeout_transport.deleted is True
    assert "SECURITY_EVENT: Failed to clean up diagnostic container" in caplog.text


def test_runtime_executes_claimed_diagnostic_job_and_reports_result(tmp_path: Path) -> None:
    cfg = AgentConfig(api_base_url="https://api.nexttrace.example", state_dir=tmp_path)
    calls: list[tuple[str, str, dict[str, Any] | None]] = []

    class _MockSandbox:
        @property
        def provider_name(self) -> str:
            return "docker"

        def is_available(self) -> bool:
            return True

        def run_isolated(self, request: SandboxRequest) -> SandboxOutcome:
            return SandboxOutcome(
                status="succeeded",
                sandbox_provider="docker",
                image_digest="sha256:" + "a" * 64,
                duration_ms=42,
                output={"total_matches": 1, "secret": "Bearer ntd_should_be_redacted"},
            )

    class _MockTransport(AgentHttpTransport):
        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, Any] | None = None,
            bearer_token: str | None = None,
            retryable: bool = True,
        ) -> HttpResponse:
            calls.append((method, path, payload))
            if path == "/api/v1/agent/heartbeat":
                return HttpResponse(
                    200,
                    {
                        "device_id": "dev-1",
                        "status": "active",
                        "last_seen_at": "2026-12-04T10:00:00Z",
                        "heartbeat_interval_seconds": 30,
                    },
                )
            if path == "/api/v1/agent/jobs/next":
                return HttpResponse(
                    200,
                    {
                        "protocol_version": "1.0",
                        "job": {
                            "job_id": "job-99",
                            "protocol_version": "1.0",
                            "capability_id": "diagnostic.log_pattern_analysis",
                            "status": "claimed",
                            "correlation_id": "corr-99",
                            "parameters": {"log_excerpt": "502 error", "rule_set": "all"},
                            "expires_at": (datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
                        },
                    },
                )
            return HttpResponse(200, {"status": "ok"})

    runtime = AgentRuntime(
        cfg,
        transport=_MockTransport(cfg),
        dispatcher=JobDispatcher(sandbox=_MockSandbox()),
    )
    runtime.run_once("ntd_token")

    paths = [c[1] for c in calls]
    assert "/api/v1/agent/jobs/job-99/status" in paths
    assert "/api/v1/agent/jobs/job-99/result" in paths
    result_call = [c for c in calls if c[1].endswith("/result")][0]
    assert result_call[2] is not None
    assert result_call[2]["status"] == "succeeded"
    assert "ntd_should_be_redacted" not in json.dumps(result_call[2])

    # Protocol rejects unknown capability or disallowed command keys
    with pytest.raises(ProtocolValidationError):
        parse_and_validate_job_envelope(
            {
                "protocol_version": "1.0",
                "job": {
                    "job_id": "bad",
                    "capability_id": "diagnostic.log_pattern_analysis",
                    "status": "claimed",
                    "parameters": {"log_excerpt": "x", "entrypoint": "/bin/sh"},
                    "expires_at": (datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
                },
            }
        )
