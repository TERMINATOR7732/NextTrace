"""Administrative management CLI for NextTrace bootstrap and local demo provisioning."""

from __future__ import annotations

import argparse
import getpass
import os
import sys

from app.core.config import get_settings
from app.core.domain_errors import ConflictError, DomainValidationError
from app.database.session import get_session_factory
from app.repositories.identity import UserRepository
from app.services.bootstrap import bootstrap_platform_admin, seed_local_demo_data


def _cmd_bootstrap_admin(args: argparse.Namespace) -> int:
    settings = get_settings()
    if settings.database_url is None:
        print("ERROR: DATABASE_URL is not configured.", file=sys.stderr)
        return 1

    password: str | None = args.password
    if password is None and not args.generate_password:
        env_pw = os.environ.get("NEXTTRACE_ADMIN_PASSWORD")
        if env_pw:
            password = env_pw
        elif sys.stdin.isatty():
            password = getpass.getpass("Platform Admin password: ")
        else:
            print(
                "ERROR: Provide --password, NEXTTRACE_ADMIN_PASSWORD, "
                "or --generate-password (dev only).",
                file=sys.stderr,
            )
            return 1

    factory = get_session_factory(settings)
    if factory is None:
        print("ERROR: DATABASE_URL is not configured.", file=sys.stderr)
        return 1

    with factory() as session:
        try:
            result = bootstrap_platform_admin(
                session,
                email=args.email,
                password=password,
                display_name=args.display_name,
                settings=settings,
                allow_generate_password=bool(args.generate_password),
            )
            session.commit()
        except (ConflictError, DomainValidationError) as exc:
            session.rollback()
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

    print(f"Platform Admin provisioned: {result.email} (id={result.user_id})")
    if result.generated_password is not None:
        print(f"Generated password (shown once): {result.generated_password}")
    return 0


def _cmd_seed_demo(args: argparse.Namespace) -> int:
    settings = get_settings()
    if settings.database_url is None:
        print("ERROR: DATABASE_URL is not configured.", file=sys.stderr)
        return 1

    factory = get_session_factory(settings)
    if factory is None:
        print("ERROR: DATABASE_URL is not configured.", file=sys.stderr)
        return 1

    with factory() as session:
        admin_user = UserRepository(session).get_by_email(args.admin_email.strip().lower())
        if admin_user is None:
            print(
                f"ERROR: Platform Admin '{args.admin_email}' not found. Run bootstrap-admin first.",
                file=sys.stderr,
            )
            return 1
        try:
            result = seed_local_demo_data(
                session,
                admin_user_id=admin_user.id,
                settings=settings,
            )
            session.commit()
        except (ConflictError, DomainValidationError) as exc:
            session.rollback()
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

    print(f"Demo organization created: {result.organization_slug} ({result.organization_id})")
    print("Demo accounts (passwords shown once):")
    for acct in result.accounts:
        print(f"  - {acct.role_label}: {acct.email} / {acct.password}")
    print(f"Tickets: {', '.join(result.ticket_references)}")
    print(f"Incident: {result.incident_reference} | Problem: {result.problem_reference}")
    print(f"Articles: {', '.join(result.article_references)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nexttrace-cli", description="NextTrace management CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    boot = sub.add_parser("bootstrap-admin", help="Provision the initial Platform Admin account")
    boot.add_argument("--email", required=True, help="Platform Admin email address")
    boot.add_argument(
        "--display-name",
        default="Platform Administrator",
        help="Display name for the Platform Admin",
    )
    boot.add_argument("--password", default=None, help="Explicit password (recommended in prod)")
    boot.add_argument(
        "--generate-password",
        action="store_true",
        help="Generate a secure random password (development/test only)",
    )
    boot.set_defaults(func=_cmd_bootstrap_admin)

    seed = sub.add_parser("seed-demo", help="Provision local development demo users and data")
    seed.add_argument(
        "--admin-email",
        default="admin@nexttrace.local",
        help="Existing Platform Admin email to own demo setup",
    )
    seed.set_defaults(func=_cmd_seed_demo)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
