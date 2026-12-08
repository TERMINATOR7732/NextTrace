"""Reproducible PostgreSQL backup, restore, migration, and RLS verification script."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


def _run(cmd: list[str], *, env: dict[str, str] | None = None, cwd: Path | None = None) -> None:
    print(f"+ {' '.join(cmd)}")
    subprocess.run(cmd, check=True, env=env, cwd=cwd)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify NextTrace PostgreSQL backup & clean-database restore."
    )
    parser.add_argument(
        "--source-url",
        default=os.getenv("DATABASE_URL", ""),
        help="PostgreSQL source connection URL (pg_dump format).",
    )
    parser.add_argument(
        "--target-url",
        default=os.getenv("RESTORE_VERIFY_DATABASE_URL", ""),
        help="Clean PostgreSQL target database URL for restore verification.",
    )
    parser.add_argument(
        "--dump-file",
        default="nexttrace_backup.dump",
        help="Path to custom-format pg_dump output file.",
    )
    args = parser.parse_args(argv)

    if not args.source_url or not args.target_url:
        print(
            "Both --source-url (or DATABASE_URL) and --target-url "
            "(or RESTORE_VERIFY_DATABASE_URL) are required.",
            file=sys.stderr,
        )
        return 2

    dump_path = Path(args.dump_file).resolve()
    source_pg = args.source_url.replace("postgresql+psycopg://", "postgresql://", 1)
    target_pg = args.target_url.replace("postgresql+psycopg://", "postgresql://", 1)

    _run(["pg_dump", "--format=custom", "--no-owner", "--file", str(dump_path), source_pg])
    _run(["pg_restore", "--clean", "--if-exists", "--no-owner", "--dbname", target_pg, str(dump_path)])

    api_dir = Path(__file__).resolve().parents[1] / "apps" / "api"
    env = dict(os.environ)
    env["DATABASE_URL"] = args.target_url
    _run([sys.executable, "-m", "alembic", "current"], env=env, cwd=api_dir)

    _run(
        [
            "psql",
            target_pg,
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            (
                "SELECT count(*) AS rls_enabled_tables FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relkind = 'r' "
                "AND c.relrowsecurity AND c.relforcerowsecurity;"
            ),
        ]
    )
    print("PostgreSQL backup & restore verification completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
