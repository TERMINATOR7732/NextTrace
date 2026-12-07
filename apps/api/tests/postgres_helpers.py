"""Shared helpers and fixtures for live PostgreSQL integration, RLS, and concurrency tests."""

from __future__ import annotations

import os
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from app.core.config import Settings
from app.services.role_catalog import seed_role_and_permission_catalog
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker


def get_postgres_urls() -> tuple[str, str]:
    """Return (app_url, admin_url) for PostgreSQL integration tests, or skip cleanly."""
    app_url = (os.getenv("TEST_DATABASE_URL") or "").strip()
    require_pg = os.getenv("REQUIRE_POSTGRES_INTEGRATION") == "1"
    if not app_url:
        if require_pg:
            pytest.fail(
                "REQUIRE_POSTGRES_INTEGRATION=1 is set, but TEST_DATABASE_URL is missing."
            )
        pytest.skip("TEST_DATABASE_URL is not set; skipping live PostgreSQL integration test")
    admin_url = (os.getenv("TEST_ADMIN_DATABASE_URL") or app_url).strip()
    return app_url, admin_url


def make_pg_settings(database_url: str, *, local_attachment_root: str | None = None) -> Settings:
    """Build fast deterministic Settings for PostgreSQL-backed integration tests."""
    kwargs: dict[str, object] = {
        "_env_file": None,
        "app_env": "test",
        "database_url": database_url,
        "cors_origins": "http://localhost:5173",
        "argon2_time_cost": 2,
        "argon2_memory_cost_kib": 19456,
        "argon2_parallelism": 1,
        "session_cookie_secure": False,
        "auth_csrf_secret": "test-csrf-secret-value-at-least-32-chars",
        "db_pool_size": 5,
        "db_max_overflow": 5,
        "notification_worker_max_attempts": 3,
        "notification_sla_warning_minutes": 30,
    }
    if local_attachment_root is not None:
        kwargs["attachment_storage_provider"] = "local"
        kwargs["attachment_local_root"] = local_attachment_root
    return Settings(**kwargs)  # type: ignore[arg-type]


def build_alembic_config(database_url: str) -> Config:
    """Create an Alembic Config pointing at apps/api/migrations for the target URL."""
    api_root = Path(__file__).resolve().parents[1]
    cfg = Config(str(api_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    return cfg


def ensure_migrated_head(admin_url: str) -> None:
    """Run Alembic upgrade head against the PostgreSQL database."""
    command.upgrade(build_alembic_config(admin_url), "head")


def reset_database_data(admin_url: str) -> None:
    """Truncate all domain tables deterministically and re-seed RBAC role/permission catalog."""
    engine = create_engine(admin_url, future=True)
    try:
        with engine.begin() as conn:
            tables = [
                row[0]
                for row in conn.execute(
                    text(
                        "SELECT tablename FROM pg_tables "
                        "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
                    )
                ).fetchall()
            ]
            if tables:
                quoted = ", ".join(f'"{t}"' for t in sorted(tables))
                conn.execute(text(f"TRUNCATE TABLE {quoted} RESTART IDENTITY CASCADE"))

        factory = sessionmaker(
            bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
        )
        with factory() as session:
            seed_role_and_permission_catalog(session)
            session.commit()
    finally:
        engine.dispose()


@contextmanager
def pg_engine_and_factory(
    app_url: str,
    *,
    pool_size: int = 5,
    max_overflow: int = 5,
) -> Generator[tuple[Engine, sessionmaker[Session]], None, None]:
    """Context manager yielding a real PostgreSQL Engine and sessionmaker."""
    engine = create_engine(
        app_url,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_pre_ping=True,
        future=True,
    )
    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )
    try:
        yield engine, factory
    finally:
        engine.dispose()
