"""M17 Windows packaging, runtime resilience, single-instance lock, and credential tests."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from nexttrace_agent.cli import _build_parser
from nexttrace_agent.cli import main as cli_main
from nexttrace_agent.config import (
    AgentConfig,
    ConfigValidationError,
    load_agent_config,
    save_agent_config,
)
from nexttrace_agent.enrollment import (
    AlreadyEnrolledError,
    enroll_agent,
    rotate_agent_credential_locally,
    validate_enrollment_code_syntax,
)
from nexttrace_agent.identity import DeviceIdentity, save_identity
from nexttrace_agent.platform.credentials import CredentialStore, WindowsDpapiProtector
from nexttrace_agent.platform.instance_lock import (
    AgentInstanceCoordinator,
    DuplicateInstanceError,
    is_instance_running,
    signal_running_agent_stop,
)
from nexttrace_agent.platform.permissions import restrict_file_permissions
from nexttrace_agent.platform.windows_startup import (
    disable_windows_autostart,
    enable_windows_autostart,
    is_autostart_enabled,
)
from nexttrace_agent.runtime import (
    AgentRuntime,
    compute_reconnect_delay_seconds,
    load_runtime_state,
)
from nexttrace_agent.transport import (
    AgentHttpTransport,
    HttpResponse,
    TransportError,
    UnauthorizedDeviceError,
)


class _MemProtector:
    def protect(self, plaintext: bytes) -> bytes:
        return b"ENC:" + plaintext

    def unprotect(self, protected: bytes) -> bytes:
        return protected[4:]


def test_config_json_roundtrip_and_secret_rejection(tmp_path: Path) -> None:
    cfg = AgentConfig(
        api_base_url="https://support.nexttrace.example/",
        state_dir=tmp_path,
        heartbeat_interval_seconds=45,
        poll_interval_seconds=20,
    )
    saved_path = save_agent_config(cfg)
    assert saved_path.is_file()
    raw = json.loads(saved_path.read_text(encoding="utf-8"))
    assert raw["api_base_url"] == "https://support.nexttrace.example"
    assert "device_token" not in raw
    assert "enrollment_code" not in raw

    reloaded = load_agent_config(tmp_path)
    assert reloaded is not None
    assert reloaded.heartbeat_interval_seconds == 45
    assert reloaded.poll_interval_seconds == 20

    for secret_key in ("device_token", "enrollment_code", "token", "secret", "password"):
        saved_path.write_text(
            json.dumps(
                {
                    "api_base_url": "https://support.nexttrace.example",
                    secret_key: "must-be-rejected",
                }
            ),
            encoding="utf-8",
        )
        with pytest.raises(ConfigValidationError, match="secret"):
            load_agent_config(tmp_path)


def test_already_enrolled_guard_force_and_url_change_policy(tmp_path: Path) -> None:
    class _EnrollTransport(AgentHttpTransport):
        def __init__(self, config: AgentConfig, *, token: str = "ntd_first_secret") -> None:
            super().__init__(config)
            self.token = token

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
                        "device_id": "11111111-1111-4111-8111-111111111111",
                        "device_token": self.token,
                        "device_name": "WIN11-PSE",
                        "owner_display_name": "PSE User",
                        "heartbeat_interval_seconds": 60,
                    },
                )
            if path == "/api/v1/agent/rotate-credential":
                return HttpResponse(
                    200,
                    {
                        "device_id": "11111111-1111-4111-8111-111111111111",
                        "device_token": "ntd_rotated_secret_999",
                        "rotated_at": "2026-12-14T12:00:00Z",
                        "heartbeat_interval_seconds": 60,
                    },
                )
            raise AssertionError(f"Unexpected path {path}")

    with pytest.raises(ValueError):
        validate_enrollment_code_syntax("short")
    with pytest.raises(ValueError):
        validate_enrollment_code_syntax("NT-AG-has space")

    cfg1 = AgentConfig(api_base_url="https://api1.nexttrace.example", state_dir=tmp_path)
    store = CredentialStore(cfg1.credential_path, protector=_MemProtector())

    identity = enroll_agent(
        cfg1,
        enrollment_code="NT-AG-valid-pairing-code-1",
        transport=_EnrollTransport(cfg1, token="ntd_first_secret"),
        credential_store=store,
    )
    assert identity.api_base_url == "https://api1.nexttrace.example"
    assert store.load_token() == "ntd_first_secret"
    assert cfg1.config_path.is_file()

    # Re-enroll without --force must fail cleanly without overwriting token
    with pytest.raises(AlreadyEnrolledError):
        enroll_agent(
            cfg1,
            enrollment_code="NT-AG-valid-pairing-code-2",
            transport=_EnrollTransport(cfg1, token="ntd_should_not_overwrite"),
            credential_store=store,
        )
    assert store.load_token() == "ntd_first_secret"

    # Switching server URL even with --force requires allow_url_change=True
    cfg2 = AgentConfig(api_base_url="https://api2.nexttrace.example", state_dir=tmp_path)
    with pytest.raises(ConfigValidationError, match="allow-url-change"):
        enroll_agent(
            cfg2,
            enrollment_code="NT-AG-valid-pairing-code-3",
            force=True,
            transport=_EnrollTransport(cfg2, token="ntd_new_url_token"),
            credential_store=store,
        )

    # Explicit force + allow_url_change succeeds
    updated = enroll_agent(
        cfg2,
        enrollment_code="NT-AG-valid-pairing-code-4",
        force=True,
        allow_url_change=True,
        transport=_EnrollTransport(cfg2, token="ntd_new_url_token"),
        credential_store=store,
    )
    assert updated.api_base_url == "https://api2.nexttrace.example"
    assert store.load_token() == "ntd_new_url_token"

    # Credential rotation replaces token locally cleanly
    rotated = rotate_agent_credential_locally(
        cfg2,
        transport=_EnrollTransport(cfg2),
        credential_store=store,
    )
    assert rotated["device_id"] == "11111111-1111-4111-8111-111111111111"
    assert store.load_token() == "ntd_rotated_secret_999"


def test_reconnect_backoff_bounds_and_recovery_runtime_state(tmp_path: Path) -> None:
    d1 = compute_reconnect_delay_seconds(1, base_seconds=5.0, max_seconds=60.0, jitter_ratio=0.0)
    d2 = compute_reconnect_delay_seconds(2, base_seconds=5.0, max_seconds=60.0, jitter_ratio=0.0)
    d5 = compute_reconnect_delay_seconds(5, base_seconds=5.0, max_seconds=60.0, jitter_ratio=0.0)
    assert (d1, d2, d5) == (5.0, 10.0, 60.0)

    jittered = compute_reconnect_delay_seconds(
        2, base_seconds=5.0, max_seconds=60.0, jitter_ratio=0.2, rng=lambda lo, _hi: lo
    )
    assert 8.0 <= jittered <= 12.0

    cfg = AgentConfig(
        api_base_url="https://api.nexttrace.example",
        state_dir=tmp_path,
        poll_interval_seconds=5,
    )
    store = CredentialStore(cfg.credential_path, protector=_MemProtector())
    store.save_token("ntd_runtime_token")
    save_identity(
        cfg.identity_path,
        DeviceIdentity(
            device_id="22222222-2222-4222-8222-222222222222",
            device_name="WIN11-RETRY",
            owner_display_name="PSE User",
            api_base_url=cfg.api_base_url,
            os_family="Windows",
            os_version="11",
            architecture="AMD64",
            agent_version="0.7.0",
            enrolled_at="2026-12-14T10:00:00Z",
        ),
    )

    class _FlakyTransport(AgentHttpTransport):
        def __init__(self, config: AgentConfig) -> None:
            super().__init__(config)
            self.hb_calls = 0

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, Any] | None = None,
            bearer_token: str | None = None,
            retryable: bool = True,
        ) -> HttpResponse:
            if path == "/api/v1/agent/heartbeat":
                self.hb_calls += 1
                if self.hb_calls == 1:
                    raise TransportError("Simulated network outage")
                return HttpResponse(
                    200,
                    {
                        "device_id": "22222222-2222-4222-8222-222222222222",
                        "status": "active",
                        "last_seen_at": "2026-12-14T10:01:00Z",
                        "heartbeat_interval_seconds": 30,
                    },
                )
            return HttpResponse(200, {"protocol_version": "1.0", "job": None})

    runtime = AgentRuntime(
        cfg,
        transport=_FlakyTransport(cfg),
        credential_store=store,
    )
    # Run 2 cycles: cycle 1 fails transiently -> cycle 2 recovers to online
    fake_clock = [0.0]

    def _monotonic() -> float:
        fake_clock[0] += 100.0
        return fake_clock[0]

    rc = runtime.run_forever(
        max_cycles=2,
        install_signal_handlers=False,
        monotonic=_monotonic,
    )
    assert rc == 0
    state = load_runtime_state(tmp_path)
    assert state is not None
    assert state["state"] == "online"
    assert state["consecutive_failures"] == 0
    assert state["last_heartbeat_ok_at"] is not None


def test_single_instance_lock_and_graceful_stop_signal(tmp_path: Path) -> None:
    assert is_instance_running(tmp_path) is False
    coord1 = AgentInstanceCoordinator(tmp_path)
    coord1.acquire()
    try:
        assert is_instance_running(tmp_path) is True
        coord2 = AgentInstanceCoordinator(tmp_path)
        with pytest.raises(DuplicateInstanceError):
            coord2.acquire()

        stopped_flag = {"ok": False}

        def _waiter() -> None:
            stopped_flag["ok"] = coord1.wait_for_stop(5.0)

        t = threading.Thread(target=_waiter, daemon=True)
        t.start()
        time.sleep(0.1)
        coord1.request_stop()
        t.join(timeout=2.0)
        assert stopped_flag["ok"] is True
    finally:
        coord1.release()

    # Re-acquiring succeeds after release
    coord3 = AgentInstanceCoordinator(tmp_path)
    coord3.acquire()
    coord3.release()

    # Cross-process signal_running_agent_stop terminates a running instance cleanly
    child_script = (
        "from pathlib import Path\n"
        "from nexttrace_agent.platform.instance_lock import AgentInstanceCoordinator\n"
        f"c = AgentInstanceCoordinator(Path({str(tmp_path)!r}))\n"
        "c.acquire()\n"
        "c.install_signal_handlers()\n"
        "try:\n"
        "    print('READY', flush=True)\n"
        "    c.wait_for_stop(10.0)\n"
        "finally:\n"
        "    c.release()\n"
    )
    child_env = os.environ.copy()
    child_env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    proc = subprocess.Popen(
        [sys.executable, "-c", child_script],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=child_env,
    )
    try:
        assert proc.stdout is not None
        ready_line = proc.stdout.readline().strip()
        assert ready_line == "READY", proc.stderr.read() if proc.stderr else ""
        assert is_instance_running(tmp_path) is True
        assert signal_running_agent_stop(tmp_path, wait_seconds=5.0) is True
        proc.wait(timeout=5.0)
        assert proc.returncode == 0
    finally:
        if proc.poll() is None:
            proc.kill()


def test_cli_configure_status_and_revoke_purge(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc_cfg = cli_main(
        [
            "--state-dir",
            str(tmp_path),
            "configure",
            "--api-url",
            "http://127.0.0.1:8000",
            "--allow-insecure-localhost-http",
            "--heartbeat-interval",
            "25",
        ]
    )
    assert rc_cfg == 0
    cfg_out = json.loads(capsys.readouterr().out)
    assert cfg_out["configured"] is True
    assert (tmp_path / "config.json").is_file()

    assert cli_main(["--state-dir", str(tmp_path), "status", "--check-connectivity"]) == 0
    status_out = json.loads(capsys.readouterr().out)
    assert status_out["enrolled"] is False
    assert status_out["config_present"] is True
    assert status_out["connectivity"] == "not_enrolled"

    # Without --purge-config, config.json stays on revoke; with --purge-config it is removed
    assert cli_main(["--state-dir", str(tmp_path), "revoke"]) == 0
    capsys.readouterr()
    assert (tmp_path / "config.json").is_file()

    assert cli_main(["--state-dir", str(tmp_path), "revoke", "--purge-config"]) == 0
    capsys.readouterr()
    assert not (tmp_path / "config.json").exists()


def test_connectivity_status_checks_without_leaking_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = AgentConfig(
        api_base_url="http://127.0.0.1:8000",
        state_dir=tmp_path,
        allow_insecure_localhost_http=True,
    )
    save_agent_config(cfg)
    save_identity(
        cfg.identity_path,
        DeviceIdentity(
            device_id="33333333-3333-4333-8333-333333333333",
            device_name="WIN11-STATUS",
            owner_display_name="PSE User",
            api_base_url=cfg.api_base_url,
            os_family="Windows",
            os_version="11",
            architecture="AMD64",
            agent_version="0.7.0",
            enrolled_at="2026-12-14T10:00:00Z",
        ),
    )
    store = CredentialStore(cfg.credential_path)
    secret_tok = "ntd_super_secret_status_token"
    store.save_token(secret_tok)

    monkeypatch.setattr(
        "nexttrace_agent.cli.send_heartbeat",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(UnauthorizedDeviceError("revoked")),
    )
    assert cli_main(["--state-dir", str(tmp_path), "status", "--check-connectivity"]) == 0
    out = capsys.readouterr().out
    parsed = json.loads(out)
    assert parsed["connectivity"] == "revoked"
    assert parsed["has_protected_token"] is True
    assert secret_tok not in out


@pytest.mark.skipif(os.name != "nt", reason="Windows-specific ACL, DPAPI, and HKCU tests")
def test_windows_dpapi_acl_and_autostart_roundtrip(tmp_path: Path) -> None:
    secret_bytes = b"ntd_windows_dpapi_acl_test_token_value"
    cred_path = tmp_path / "device_token.bin"
    store = CredentialStore(cred_path, protector=WindowsDpapiProtector())
    store.save_token(secret_bytes.decode("utf-8"))
    raw_disk = cred_path.read_bytes()
    assert secret_bytes not in raw_disk
    assert store.load_token() == secret_bytes.decode("utf-8")

    # Also check explicit file ACL protection
    restrict_file_permissions(cred_path)
    import subprocess

    ps_check = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            (
                f"$acl = Get-Acl -LiteralPath '{cred_path}'; "
                "$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value; "
                "$sidType = [System.Security.Principal.SecurityIdentifier]; "
                "$rules = @($acl.Access | ForEach-Object { "
                "$_.IdentityReference.Translate($sidType).Value "
                "}); "
                "if (-not $acl.AreAccessRulesProtected) { exit 2 }; "
                "if ($rules.Count -ne 1 -or $rules[0] -ne $user) { exit 3 }"
            ),
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert ps_check.returncode == 0, ps_check.stderr

    # Disposable registry test value (cleaned in finally)
    test_val_name = "NextTraceDiagnosticAgentTestM17"
    fake_exe = tmp_path / "nexttrace-agent.exe"
    fake_exe.write_bytes(b"")
    try:
        cmd = enable_windows_autostart(
            executable=fake_exe,
            state_dir=tmp_path,
            value_name=test_val_name,
        )
        assert "nexttrace-agent.exe" in cmd
        parsed = _build_parser().parse_args(["--state-dir", str(tmp_path), "run"])
        assert parsed.command == "run"
        assert parsed.state_dir == tmp_path
        assert is_autostart_enabled(test_val_name) == cmd
    finally:
        disable_windows_autostart(test_val_name)
    assert is_autostart_enabled(test_val_name) is None
