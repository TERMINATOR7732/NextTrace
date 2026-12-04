"""Unit and mocked-HTTP tests for the NextTrace local diagnostic agent (M06)."""

from __future__ import annotations

import io
import json
import os
import ssl
import threading
import urllib.error
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from nexttrace_agent import __protocol_version__, __version__
from nexttrace_agent.capabilities import (
    ALLOWLISTED_CAPABILITIES,
    UnsupportedCapabilityError,
    describe_safe_capability,
    is_capability_allowed,
)
from nexttrace_agent.cli import main as cli_main
from nexttrace_agent.config import AgentConfig, ConfigValidationError
from nexttrace_agent.enrollment import enroll_agent, revoke_local_enrollment
from nexttrace_agent.heartbeat import build_heartbeat_payload, send_heartbeat
from nexttrace_agent.identity import (
    DeviceIdentity,
    collect_host_platform_info,
    delete_identity,
    load_identity,
    save_identity,
)
from nexttrace_agent.logging import configure_logging, redact_secrets
from nexttrace_agent.platform.credentials import (
    CredentialProtectionError,
    CredentialStore,
    PosixRestrictedFileProtector,
    WindowsDpapiProtector,
)
from nexttrace_agent.protocol import (
    ProtocolValidationError,
    handle_validated_job,
    parse_and_validate_job_envelope,
)
from nexttrace_agent.runtime import AgentRuntime
from nexttrace_agent.transport import (
    AgentHttpTransport,
    HttpResponse,
    UnauthorizedDeviceError,
    UnexpectedServerResponseError,
    build_ssl_context,
)


class _FakeHttpResponse:
    def __init__(self, status: int, body: bytes) -> None:
        self.status = status
        self._body = body

    def read(self, size: int = -1) -> bytes:
        if size < 0:
            return self._body
        return self._body[:size]

    def __enter__(self) -> _FakeHttpResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_config_validation_enforces_https_and_bounds(tmp_path: Path) -> None:
    cfg = AgentConfig(api_base_url="https://api.nexttrace.example/", state_dir=tmp_path)
    assert cfg.api_base_url == "https://api.nexttrace.example"

    with pytest.raises(ConfigValidationError, match="HTTPS"):
        AgentConfig(api_base_url="http://api.nexttrace.example", state_dir=tmp_path)

    with pytest.raises(ConfigValidationError, match="embedded credentials"):
        AgentConfig(api_base_url="https://user:pass@api.nexttrace.example", state_dir=tmp_path)

    with pytest.raises(ConfigValidationError, match="TLS verification"):
        AgentConfig(
            api_base_url="https://api.nexttrace.example",
            state_dir=tmp_path,
            verify_tls=False,
        )

    with pytest.raises(ConfigValidationError, match="ca_bundle_path"):
        AgentConfig(
            api_base_url="https://api.nexttrace.example",
            state_dir=tmp_path,
            ca_bundle_path=tmp_path / "missing.pem",
        )

    local_cfg = AgentConfig(
        api_base_url="http://127.0.0.1:8000",
        state_dir=tmp_path,
        allow_insecure_localhost_http=True,
    )
    assert local_cfg.api_base_url == "http://127.0.0.1:8000"


def test_device_identity_persistence_roundtrip(tmp_path: Path) -> None:
    host = collect_host_platform_info(device_name="PSE-LAPTOP-01")
    assert host.device_name == "PSE-LAPTOP-01"
    assert host.agent_version == __version__

    identity = DeviceIdentity(
        device_id="00000000-0000-0000-0000-000000000001",
        device_name=host.device_name,
        owner_display_name="Internal PSE",
        api_base_url="https://api.nexttrace.example",
        os_family=host.os_family,
        os_version=host.os_version,
        architecture=host.architecture,
        agent_version=host.agent_version,
        enrolled_at="2026-12-04T10:00:00+00:00",
    )
    path = tmp_path / "identity.json"
    save_identity(path, identity)
    loaded = load_identity(path)
    assert loaded == identity

    delete_identity(path)
    assert load_identity(path) is None


def test_credential_protection_dpapi_mock_and_posix_fallback(tmp_path: Path) -> None:
    class _MockProtector:
        def protect(self, plaintext: bytes) -> bytes:
            return b"DPAPI:" + plaintext[::-1]

        def unprotect(self, protected: bytes) -> bytes:
            assert protected.startswith(b"DPAPI:")
            return protected[6:][::-1]

    cred_path = tmp_path / "device_token.bin"
    store = CredentialStore(cred_path, protector=_MockProtector())
    store.save_token("ntda_secret_token_123")
    raw_bytes = cred_path.read_bytes()
    assert b"ntda_secret_token_123" not in raw_bytes
    assert store.load_token() == "ntda_secret_token_123"
    store.delete_token()
    assert store.load_token() is None

    posix = PosixRestrictedFileProtector()
    wrapped = posix.protect(b"ntda_posix")
    assert posix.unprotect(wrapped) == b"ntda_posix"
    with pytest.raises(CredentialProtectionError):
        posix.unprotect(b"corrupted")

    if os.name == "nt":
        dpapi_store = CredentialStore(tmp_path / "dpapi.bin", protector=WindowsDpapiProtector())
        dpapi_store.save_token("ntda_windows_dpapi_roundtrip")
        assert b"ntda_windows_dpapi_roundtrip" not in (tmp_path / "dpapi.bin").read_bytes()
        assert dpapi_store.load_token() == "ntda_windows_dpapi_roundtrip"


def test_tls_verification_configuration(tmp_path: Path) -> None:
    cfg = AgentConfig(api_base_url="https://api.nexttrace.example", state_dir=tmp_path)
    ctx = build_ssl_context(cfg)
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True
    assert ctx.minimum_version == ssl.TLSVersion.TLSv1_2


def test_invalid_server_responses_and_oversized_body(tmp_path: Path) -> None:
    cfg = AgentConfig(
        api_base_url="https://api.nexttrace.example",
        state_dir=tmp_path,
        max_retries=0,
        max_response_bytes=1024,
    )
    transport = AgentHttpTransport(cfg)

    with patch.object(
        transport._opener,
        "open",
        return_value=_FakeHttpResponse(200, b"not-json"),
    ), pytest.raises(UnexpectedServerResponseError, match="invalid JSON"):
        transport.request_json("GET", "/api/v1/agent/jobs/next", retryable=False)

    with patch.object(
        transport._opener,
        "open",
        return_value=_FakeHttpResponse(200, b'["array"]'),
    ), pytest.raises(UnexpectedServerResponseError, match="JSON object"):
        transport.request_json("GET", "/api/v1/agent/jobs/next", retryable=False)

    with patch.object(
        transport._opener,
        "open",
        return_value=_FakeHttpResponse(200, b"x" * 1025),
    ), pytest.raises(UnexpectedServerResponseError, match="max_response_bytes"):
        transport.request_json("GET", "/api/v1/agent/jobs/next", retryable=False)


def test_timeout_and_bounded_retry_behavior(tmp_path: Path) -> None:
    cfg = AgentConfig(
        api_base_url="https://api.nexttrace.example",
        state_dir=tmp_path,
        max_retries=2,
        backoff_base_seconds=0.0,
    )
    transport = AgentHttpTransport(cfg)
    calls = 0

    def _flaky_open(_req: object, timeout: float = 0.0) -> _FakeHttpResponse:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise urllib.error.HTTPError(
                "https://api.nexttrace.example/api/v1/agent/heartbeat",
                503,
                "Service Unavailable",
                hdrs=None,  # type: ignore[arg-type]
                fp=io.BytesIO(b""),
            )
        return _FakeHttpResponse(
            200,
            json.dumps(
                {
                    "device_id": "dev-1",
                    "status": "active",
                    "last_seen_at": "2026-12-04T10:00:00Z",
                    "heartbeat_interval_seconds": 30,
                }
            ).encode("utf-8"),
        )

    with (
        patch("nexttrace_agent.transport.time.sleep", return_value=None),
        patch.object(transport._opener, "open", side_effect=_flaky_open),
    ):
        ack = send_heartbeat(transport, bearer_token="ntda_valid")
    assert calls == 3
    assert ack.device_id == "dev-1"

    def _unauthorized(_req: object, timeout: float = 0.0) -> _FakeHttpResponse:
        raise urllib.error.HTTPError(
            "https://api.nexttrace.example/api/v1/agent/heartbeat",
            401,
            "Unauthorized",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(b""),
        )

    with (
        patch.object(transport._opener, "open", side_effect=_unauthorized),
        pytest.raises(UnauthorizedDeviceError),
    ):
        send_heartbeat(transport, bearer_token="ntda_revoked")


def test_heartbeat_payload_serialization() -> None:
    payload = build_heartbeat_payload()
    assert payload["agent_version"] == __version__
    assert payload["capabilities"] == list(ALLOWLISTED_CAPABILITIES)
    assert payload["health_status"] == "healthy"
    assert isinstance(payload["os_family"], str)
    assert isinstance(payload["os_version"], str)


def test_capability_allowlist_and_unknown_rejection() -> None:
    for cap in ALLOWLISTED_CAPABILITIES:
        assert is_capability_allowed(cap) is True
        assert isinstance(describe_safe_capability(cap), dict)

    for bad in ("shell.exec", "powershell.run", "docker.inspect", "system.rm"):
        assert is_capability_allowed(bad) is False
        with pytest.raises(UnsupportedCapabilityError):
            describe_safe_capability(bad)


def test_protocol_rejects_unknown_capabilities_arbitrary_commands_and_expiry() -> None:
    future = (datetime.now(UTC) + timedelta(minutes=5)).isoformat()
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()

    empty = parse_and_validate_job_envelope(
        {"protocol_version": __protocol_version__, "job": None}
    )
    assert empty is None

    valid = parse_and_validate_job_envelope(
        {
            "protocol_version": __protocol_version__,
            "job": {
                "job_id": "job-1",
                "protocol_version": __protocol_version__,
                "capability": "agent.health",
                "status": "pending",
                "expires_at": future,
                "payload": {"check": "ping"},
            },
        }
    )
    assert valid is not None
    outcome = handle_validated_job(valid)
    assert outcome["accepted"] is False

    with pytest.raises(UnsupportedCapabilityError):
        parse_and_validate_job_envelope(
            {
                "protocol_version": __protocol_version__,
                "job": {
                    "job_id": "job-2",
                    "capability": "shell.exec",
                    "status": "pending",
                    "expires_at": future,
                    "payload": {},
                },
            }
        )

    with pytest.raises(ProtocolValidationError, match="command/shell"):
        parse_and_validate_job_envelope(
            {
                "protocol_version": __protocol_version__,
                "job": {
                    "job_id": "job-3",
                    "capability": "agent.health",
                    "status": "pending",
                    "expires_at": future,
                    "payload": {"command": "whoami"},
                },
            }
        )

    with pytest.raises(ProtocolValidationError, match="expired"):
        parse_and_validate_job_envelope(
            {
                "protocol_version": __protocol_version__,
                "job": {
                    "job_id": "job-4",
                    "capability": "agent.health",
                    "status": "pending",
                    "expires_at": past,
                    "payload": {},
                },
            }
        )


def test_enrollment_revocation_and_graceful_shutdown(tmp_path: Path) -> None:
    cfg = AgentConfig(
        api_base_url="https://api.nexttrace.example",
        state_dir=tmp_path,
        poll_interval_seconds=5,
    )

    class _MockTransport(AgentHttpTransport):
        def __init__(self, config: AgentConfig, *, revoke_on_poll: bool = False) -> None:
            super().__init__(config)
            self.revoke_on_poll = revoke_on_poll

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, Any] | None = None,
            bearer_token: str | None = None,
            retryable: bool = True,
        ) -> HttpResponse:
            if path == "/api/v1/agent/enroll":
                return HttpResponse(
                    201,
                    {
                        "device_id": "dev-123",
                        "device_token": "ntda_live_secret_xyz",
                        "device_name": "PSE-BOX",
                        "owner_display_name": "Internal PSE",
                        "heartbeat_interval_seconds": 30,
                    },
                )
            if self.revoke_on_poll:
                raise UnauthorizedDeviceError("Device authentication rejected with HTTP 401.")
            if path == "/api/v1/agent/heartbeat":
                return HttpResponse(
                    200,
                    {
                        "device_id": "dev-123",
                        "status": "active",
                        "last_seen_at": "2026-12-04T10:00:00Z",
                        "heartbeat_interval_seconds": 30,
                    },
                )
            return HttpResponse(200, {"protocol_version": "1.0", "job": None})

    class _MemProtector:
        def protect(self, plaintext: bytes) -> bytes:
            return b"ENC:" + plaintext

        def unprotect(self, protected: bytes) -> bytes:
            return protected[4:]

    store = CredentialStore(cfg.credential_path, protector=_MemProtector())
    identity = enroll_agent(
        cfg,
        enrollment_code="ntec_once_123",
        device_name="PSE-BOX",
        transport=_MockTransport(cfg),
        credential_store=store,
    )
    assert identity.device_id == "dev-123"
    assert store.load_token() == "ntda_live_secret_xyz"

    stop_event = threading.Event()
    runtime = AgentRuntime(
        cfg,
        transport=_MockTransport(cfg, revoke_on_poll=False),
        credential_store=store,
        stop_event=stop_event,
    )
    assert runtime.run_forever(max_cycles=1, install_signal_handlers=False) == 0

    stop_event.set()
    assert runtime.run_forever(install_signal_handlers=False) == 0

    revoked_runtime = AgentRuntime(
        cfg,
        transport=_MockTransport(cfg, revoke_on_poll=True),
        credential_store=store,
    )
    assert revoked_runtime.run_forever(install_signal_handlers=False) == 2

    revoke_local_enrollment(cfg, credential_store=store)
    assert load_identity(cfg.identity_path) is None
    assert store.load_token() is None


def test_log_redaction_and_cli_never_expose_secrets(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sample = (
        'Authorization: Bearer ntda_super_secret_token '
        '{"device_token":"ntda_another_secret","enrollment_code":"ntec_secret_99"}'
    )
    redacted = redact_secrets(sample)
    assert "ntda_super_secret_token" not in redacted
    assert "ntda_another_secret" not in redacted
    assert "ntec_secret_99" not in redacted

    logger = configure_logging(tmp_path / "logs", verbose=True)
    logger.info("Sending Bearer ntda_secret_in_log and code ntec_code_in_log")
    for handler in logger.handlers:
        handler.flush()
        handler.close()
    logger.handlers.clear()

    log_text = (tmp_path / "logs" / "nexttrace-agent.log").read_text(encoding="utf-8")
    assert "ntda_secret_in_log" not in log_text
    assert "ntec_code_in_log" not in log_text
    assert "[REDACTED" in log_text

    assert cli_main(["--state-dir", str(tmp_path), "version"]) == 0
    out = capsys.readouterr().out
    assert __version__ in out
    assert cli_main(["--state-dir", str(tmp_path), "status"]) == 0
    status_out = capsys.readouterr().out
    assert '"enrolled": false' in status_out
