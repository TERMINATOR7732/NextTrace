"""Command-line interface for the NextTrace local diagnostic agent."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from nexttrace_agent import __protocol_version__, __version__
from nexttrace_agent.capabilities import ALLOWLISTED_CAPABILITIES
from nexttrace_agent.config import AgentConfig, ConfigValidationError, default_state_dir
from nexttrace_agent.enrollment import enroll_agent, revoke_local_enrollment
from nexttrace_agent.identity import load_identity
from nexttrace_agent.logging import configure_logging
from nexttrace_agent.platform.credentials import CredentialStore
from nexttrace_agent.runtime import AgentNotEnrolledError, AgentRuntime
from nexttrace_agent.transport import TransportError


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nexttrace-agent",
        description="NextTrace secure local diagnostic agent CLI (M06 foundation).",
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

    subparsers.add_parser("version", help="Print agent version and protocol metadata.")
    subparsers.add_parser("status", help="Show local enrollment status (never prints secrets).")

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

    subparsers.add_parser("revoke", help="Delete locally stored device credentials and identity.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    state_dir: Path = args.state_dir or default_state_dir()

    if args.command == "version":
        print(
            json.dumps(
                {
                    "agent_version": __version__,
                    "protocol_version": __protocol_version__,
                    "capabilities": list(ALLOWLISTED_CAPABILITIES),
                }
            )
        )
        return 0

    if args.command == "status":
        identity = load_identity(state_dir / "identity.json")
        store = CredentialStore(state_dir / "device_token.bin")
        has_token = (
            store.load_token() is not None
            if (state_dir / "device_token.bin").exists()
            else False
        )
        if identity is None:
            print(json.dumps({"enrolled": False, "has_protected_token": has_token}))
            return 0
        print(
            json.dumps(
                {
                    "enrolled": True,
                    "has_protected_token": has_token,
                    "device_id": identity.device_id,
                    "device_name": identity.device_name,
                    "owner_display_name": identity.owner_display_name,
                    "api_base_url": identity.api_base_url,
                    "enrolled_at": identity.enrolled_at,
                }
            )
        )
        return 0

    if args.command == "revoke":
        config = AgentConfig(
            api_base_url="https://localhost",
            state_dir=state_dir,
        )
        revoke_local_enrollment(config)
        print(json.dumps({"revoked_locally": True}))
        return 0

    logger = configure_logging(state_dir / "logs", verbose=bool(args.verbose))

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
            )
        except (ConfigValidationError, ValueError, TransportError) as exc:
            logger.error("Enrollment failed: %s", exc)
            return 1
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

    if args.command == "run":
        identity = load_identity(state_dir / "identity.json")
        api_url = args.api_url or (identity.api_base_url if identity is not None else None)
        if not api_url:
            logger.error("Agent is not enrolled and --api-url was not provided.")
            return 1
        try:
            config = AgentConfig(
                api_base_url=api_url,
                state_dir=state_dir,
                ca_bundle_path=args.ca_bundle,
                allow_insecure_localhost_http=bool(args.allow_insecure_localhost_http),
            )
            runtime = AgentRuntime(config, logger=logger)
            return runtime.run_forever(max_cycles=args.max_cycles)
        except (ConfigValidationError, AgentNotEnrolledError, TransportError) as exc:
            logger.error("Agent runtime stopped with error: %s", exc)
            return 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
