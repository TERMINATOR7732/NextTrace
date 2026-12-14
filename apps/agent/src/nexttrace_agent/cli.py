"""Command-line interface for the NextTrace local diagnostic agent."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from nexttrace_agent import __protocol_version__, __version__
from nexttrace_agent.capabilities import ALLOWLISTED_CAPABILITIES
from nexttrace_agent.config import (
    AgentConfig,
    ConfigValidationError,
    default_state_dir,
    load_agent_config,
    save_agent_config,
)
from nexttrace_agent.enrollment import (
    AlreadyEnrolledError,
    enroll_agent,
    revoke_local_enrollment,
    rotate_agent_credential_locally,
)
from nexttrace_agent.heartbeat import send_heartbeat
from nexttrace_agent.identity import collect_host_platform_info, load_identity
from nexttrace_agent.logging import configure_logging
from nexttrace_agent.platform.credentials import CredentialProtectionError, CredentialStore
from nexttrace_agent.platform.instance_lock import (
    DuplicateInstanceError,
    is_instance_running,
    read_running_pid,
    signal_running_agent_stop,
)
from nexttrace_agent.platform.windows_startup import (
    disable_windows_autostart,
    enable_windows_autostart,
    is_autostart_enabled,
    launch_detached_windows_runner,
)
from nexttrace_agent.runtime import AgentNotEnrolledError, AgentRuntime, load_runtime_state
from nexttrace_agent.transport import (
    AgentHttpTransport,
    TransportError,
    UnauthorizedDeviceError,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nexttrace-agent",
        description="NextTrace secure local diagnostic agent CLI.",
    )
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=None,
        help="Override local agent state directory.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose debug logging (secrets remain redacted).",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("version", help="Print agent version, platform, and capability metadata.")

    status_parser = subparsers.add_parser(
        "status",
        help="Show local enrollment and runtime status (never prints secrets).",
    )
    status_parser.add_argument(
        "--check-connectivity",
        action="store_true",
        help="Perform a live authenticated heartbeat check against the NextTrace server.",
    )

    config_parser = subparsers.add_parser(
        "configure",
        help="Persist non-secret operational settings to config.json.",
    )
    config_parser.add_argument("--api-url", required=True, help="HTTPS NextTrace API base URL.")
    config_parser.add_argument("--heartbeat-interval", type=int, default=30)
    config_parser.add_argument("--poll-interval", type=int, default=15)
    config_parser.add_argument("--ca-bundle", type=Path, default=None, help="Optional CA PEM path.")
    config_parser.add_argument(
        "--allow-insecure-localhost-http",
        action="store_true",
        help="Allow http://localhost or http://127.0.0.1 for local development only.",
    )

    enroll_parser = subparsers.add_parser(
        "enroll",
        help="Enroll this workstation using a one-time NextTrace enrollment code.",
    )
    enroll_parser.add_argument("--api-url", required=True, help="HTTPS NextTrace API base URL.")
    enroll_parser.add_argument("--code", required=True, help="One-time enrollment code.")
    enroll_parser.add_argument("--device-name", default=None, help="Optional device label.")
    enroll_parser.add_argument("--ca-bundle", type=Path, default=None, help="Optional CA PEM path.")
    enroll_parser.add_argument(
        "--allow-insecure-localhost-http",
        action="store_true",
        help="Allow http://localhost or http://127.0.0.1 for local development only.",
    )
    enroll_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing local device enrollment explicitly.",
    )
    enroll_parser.add_argument(
        "--allow-url-change",
        action="store_true",
        help="Confirm switching enrollment to a different NextTrace server URL.",
    )

    run_parser = subparsers.add_parser(
        "run",
        help="Run the foreground heartbeat and safe job polling loop.",
    )
    run_parser.add_argument("--api-url", default=None, help="Override enrolled API base URL.")
    run_parser.add_argument("--ca-bundle", type=Path, default=None, help="Optional CA PEM path.")
    run_parser.add_argument(
        "--max-cycles",
        type=int,
        default=None,
        help="Optional cycle cap for smoke runs.",
    )
    run_parser.add_argument(
        "--allow-insecure-localhost-http",
        action="store_true",
        help="Allow http://localhost or http://127.0.0.1 for local development only.",
    )
    run_parser.add_argument(
        "--allow-url-change",
        action="store_true",
        help="Confirm overriding saved server API URL.",
    )

    subparsers.add_parser(
        "start",
        help="Start the enrolled diagnostic agent in the background (single instance enforced).",
    )
    subparsers.add_parser(
        "stop",
        help="Gracefully stop the running background agent instance for this state directory.",
    )

    rotate_parser = subparsers.add_parser(
        "rotate-token",
        help="Rotate the enrolled agent's Bearer token cleanly with the backend.",
    )
    rotate_parser.add_argument("--api-url", default=None, help="Optional API base URL override.")
    rotate_parser.add_argument("--ca-bundle", type=Path, default=None)
    rotate_parser.add_argument("--allow-insecure-localhost-http", action="store_true")

    subparsers.add_parser(
        "install-autostart",
        help="Enable user-level Windows logon autostart for the NextTrace agent.",
    )
    subparsers.add_parser(
        "uninstall-autostart",
        help="Remove user-level Windows logon autostart for the NextTrace agent.",
    )

    revoke_parser = subparsers.add_parser(
        "revoke",
        help="Delete locally stored device credentials and identity.",
    )
    revoke_parser.add_argument(
        "--purge-config",
        action="store_true",
        help="Also delete non-secret config.json from the local state directory.",
    )
    return parser


def _resolve_runtime_config(
    *,
    state_dir: Path,
    api_url: str | None,
    ca_bundle: Path | None,
    allow_insecure_localhost_http: bool,
    allow_url_change: bool = False,
) -> AgentConfig:
    identity = load_identity(state_dir / "identity.json")
    overrides: dict[str, Any] = {}
    if api_url:
        overrides["api_base_url"] = api_url
    if ca_bundle is not None:
        overrides["ca_bundle_path"] = ca_bundle
    if allow_insecure_localhost_http:
        overrides["allow_insecure_localhost_http"] = True

    saved = load_agent_config(state_dir, overrides=overrides)
    if saved is not None:
        if (
            identity is not None
            and api_url
            and identity.api_base_url.rstrip("/") != saved.api_base_url.rstrip("/")
            and not allow_url_change
        ):
            raise ConfigValidationError(
                "Requested --api-url differs from enrolled server URL; pass --allow-url-change."
            )
        return saved

    resolved_url = api_url or (identity.api_base_url if identity is not None else None)
    if not resolved_url:
        raise ConfigValidationError("Agent is not enrolled and --api-url was not provided.")
    if (
        identity is not None
        and api_url
        and identity.api_base_url.rstrip("/") != api_url.strip().rstrip("/")
        and not allow_url_change
    ):
        raise ConfigValidationError(
            "Requested --api-url differs from enrolled server URL; pass --allow-url-change."
        )
    return AgentConfig(
        api_base_url=resolved_url,
        state_dir=state_dir,
        ca_bundle_path=ca_bundle,
        allow_insecure_localhost_http=allow_insecure_localhost_http,
    )


def _current_executable_path() -> Path:
    return Path(sys.executable).resolve()


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    state_dir: Path = (args.state_dir or default_state_dir()).resolve()

    if args.command == "version":
        host = collect_host_platform_info()
        print(
            json.dumps(
                {
                    "agent_version": __version__,
                    "protocol_version": __protocol_version__,
                    "os_family": host.os_family,
                    "architecture": host.architecture,
                    "capabilities": list(ALLOWLISTED_CAPABILITIES),
                }
            )
        )
        return 0

    if args.command == "status":
        identity = load_identity(state_dir / "identity.json")
        store = CredentialStore(state_dir / "device_token.bin")
        token_exists = (state_dir / "device_token.bin").exists()
        token_readable = False
        token_value: str | None = None
        if token_exists:
            try:
                token_value = store.load_token()
                token_readable = token_value is not None
            except CredentialProtectionError:
                token_readable = False

        runtime_state = load_runtime_state(state_dir)
        config_present = (state_dir / "config.json").is_file()
        autostart_cmd = is_autostart_enabled()

        if identity is None:
            payload: dict[str, Any] = {
                "enrolled": False,
                "has_protected_token": token_readable,
                "config_present": config_present,
                "autostart_enabled": autostart_cmd is not None,
                "runtime_state": runtime_state,
            }
            if bool(getattr(args, "check_connectivity", False)):
                payload["connectivity"] = "not_enrolled"
            print(json.dumps(payload))
            return 0

        payload = {
            "enrolled": True,
            "has_protected_token": token_readable,
            "config_present": config_present,
            "autostart_enabled": autostart_cmd is not None,
            "device_id": identity.device_id,
            "device_name": identity.device_name,
            "owner_display_name": identity.owner_display_name,
            "api_base_url": identity.api_base_url,
            "enrolled_at": identity.enrolled_at,
            "runtime_state": runtime_state,
        }
        if bool(getattr(args, "check_connectivity", False)):
            if not token_value:
                payload["connectivity"] = "missing_credential"
            else:
                try:
                    cfg = _resolve_runtime_config(
                        state_dir=state_dir,
                        api_url=None,
                        ca_bundle=None,
                        allow_insecure_localhost_http=False,
                    )
                    ack = send_heartbeat(AgentHttpTransport(cfg), bearer_token=token_value)
                    payload["connectivity"] = "online"
                    payload["server_status"] = ack.status
                    payload["last_seen_at"] = ack.last_seen_at
                except UnauthorizedDeviceError:
                    payload["connectivity"] = "revoked"
                except (ConfigValidationError, TransportError):
                    payload["connectivity"] = "unreachable"
        print(json.dumps(payload))
        return 0

    if args.command == "install-autostart":
        if os.name != "nt":
            print(json.dumps({"supported": False, "autostart": False}))
            return 0
        cmd = enable_windows_autostart(executable=_current_executable_path())
        print(json.dumps({"supported": True, "autostart": True, "command": cmd}))
        return 0

    if args.command == "uninstall-autostart":
        removed = disable_windows_autostart()
        print(json.dumps({"autostart": False, "removed": removed}))
        return 0

    if args.command == "stop":
        stopped = signal_running_agent_stop(state_dir, wait_seconds=10.0)
        print(json.dumps({"stopped": stopped}))
        return 0

    if args.command == "revoke":
        signal_running_agent_stop(state_dir, wait_seconds=5.0)
        config = AgentConfig(
            api_base_url="https://localhost",
            state_dir=state_dir,
        )
        revoke_local_enrollment(config, purge_config=bool(args.purge_config))
        print(json.dumps({"revoked_locally": True}))
        return 0

    logger = configure_logging(state_dir / "logs", verbose=bool(args.verbose))

    if args.command == "configure":
        try:
            config = AgentConfig(
                api_base_url=args.api_url,
                state_dir=state_dir,
                heartbeat_interval_seconds=args.heartbeat_interval,
                poll_interval_seconds=args.poll_interval,
                ca_bundle_path=args.ca_bundle,
                allow_insecure_localhost_http=bool(args.allow_insecure_localhost_http),
            )
            cfg_path = save_agent_config(config)
        except ConfigValidationError as exc:
            logger.error("Configuration failed: %s", exc)
            return 1
        print(
            json.dumps(
                {
                    "configured": True,
                    "api_base_url": config.api_base_url,
                    "config_file": cfg_path.name,
                }
            )
        )
        return 0

    if args.command == "enroll":
        try:
            config = AgentConfig(
                api_base_url=args.api_url,
                state_dir=state_dir,
                ca_bundle_path=args.ca_bundle,
                allow_insecure_localhost_http=bool(args.allow_insecure_localhost_http),
            )
            identity = enroll_agent(
                config,
                enrollment_code=args.code,
                device_name=args.device_name,
                force=bool(args.force),
                allow_url_change=bool(args.allow_url_change),
            )
        except (ConfigValidationError, AlreadyEnrolledError, ValueError, TransportError) as exc:
            logger.error("Enrollment failed: %s", exc)
            return 1
        logger.info("Workstation enrolled cleanly as device %s.", identity.device_id)
        print(
            json.dumps(
                {
                    "enrolled": True,
                    "device_id": identity.device_id,
                    "device_name": identity.device_name,
                    "owner_display_name": identity.owner_display_name,
                    "api_base_url": identity.api_base_url,
                }
            )
        )
        return 0

    if args.command == "rotate-token":
        try:
            config = _resolve_runtime_config(
                state_dir=state_dir,
                api_url=args.api_url,
                ca_bundle=args.ca_bundle,
                allow_insecure_localhost_http=bool(args.allow_insecure_localhost_http),
            )
            result = rotate_agent_credential_locally(config)
        except (ConfigValidationError, RuntimeError, TransportError) as exc:
            logger.error("Credential rotation failed: %s", exc)
            return 1
        logger.info("Rotated device credential for device %s.", result["device_id"])
        print(json.dumps({"rotated": True, **result}))
        return 0

    if args.command == "start":
        identity = load_identity(state_dir / "identity.json")
        store = CredentialStore(state_dir / "device_token.bin")
        try:
            token_val = store.load_token()
        except CredentialProtectionError as exc:
            logger.error("Protected credential cannot be decrypted: %s", exc)
            return 1
        if identity is None or token_val is None:
            logger.error("Agent is not enrolled. Run `nexttrace-agent enroll` first.")
            return 1

        if is_instance_running(state_dir):
            logger.error("Another NextTrace diagnostic agent instance is already running.")
            return 1

        exe = _current_executable_path()
        if os.name == "nt":
            pid = launch_detached_windows_runner(executable=exe, state_dir=state_dir)
        else:
            posix_cmd = [str(exe), "--state-dir", str(state_dir), "run"]
            if exe.name.lower().startswith("python"):
                posix_cmd = [
                    str(exe),
                    "-m",
                    "nexttrace_agent.cli",
                    "--state-dir",
                    str(state_dir),
                    "run",
                ]
            proc = subprocess.Popen(
                posix_cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                close_fds=True,
            )
            pid = int(proc.pid)

        started_ok = False
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            if read_running_pid(state_dir) is not None and (
                os.name != "nt" or is_instance_running(state_dir)
            ):
                started_ok = True
                break
            time.sleep(0.15)

        if not started_ok:
            logger.error("Background agent process did not acquire instance lock within timeout.")
            return 1

        actual_pid = read_running_pid(state_dir) or pid
        logger.info("Started background agent instance (pid=%d).", actual_pid)
        print(json.dumps({"started": True, "pid": actual_pid, "device_id": identity.device_id}))
        return 0

    if args.command == "run":
        try:
            config = _resolve_runtime_config(
                state_dir=state_dir,
                api_url=args.api_url,
                ca_bundle=args.ca_bundle,
                allow_insecure_localhost_http=bool(args.allow_insecure_localhost_http),
                allow_url_change=bool(args.allow_url_change),
            )
            runtime = AgentRuntime(config, logger=logger)
            return runtime.run_forever(max_cycles=args.max_cycles)
        except (
            ConfigValidationError,
            AgentNotEnrolledError,
            DuplicateInstanceError,
            TransportError,
        ) as exc:
            logger.error("Agent runtime stopped with error: %s", exc)
            return 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
