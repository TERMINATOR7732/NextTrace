"""Database foundation, Alembic baseline, and optional live PostgreSQL tests."""

import os
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.core.config import Settings
from app.database.base import Base
from app.database.session import check_database_connection, dispose_engine


def test_sqlalchemy_base_has_naming_conventions_and_no_premature_tables() -> None:
    assert "fk" in Base.metadata.naming_convention
    assert "uq" in Base.metadata.naming_convention
    assert len(Base.metadata.tables) == 0


def test_alembic_baseline_revision_is_valid() -> None:
    api_root = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(api_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(api_root / "migrations"))

    script = ScriptDirectory.from_config(alembic_cfg)
    heads = script.get_heads()
    assert heads == ["20261203_0001"]


def test_database_connectivity_reports_not_configured_without_url() -> None:
    dispose_engine()
    ok, state = check_database_connection(Settings(_env_file=None, database_url=None))
    assert ok is False
    assert state == "not_configured"


@pytest.mark.integration
def test_live_postgres_connection_when_test_database_url_is_provided() -> None:
    test_db_url = os.getenv("TEST_DATABASE_URL")
    if not test_db_url:
        pytest.skip("TEST_DATABASE_URL is not set; skipping live PostgreSQL connectivity check")

    dispose_engine()
    try:
        settings = Settings(_env_file=None, database_url=test_db_url)
        ok, state = check_database_connection(settings)
        assert ok is True
        assert state == "ok"
    finally:
        dispose_engine()


@pytest.mark.integration
def test_alembic_upgrade_downgrade_roundtrip_when_test_database_url_is_provided() -> None:
    test_db_url = os.getenv("TEST_DATABASE_URL")
    if not test_db_url:
        pytest.skip("TEST_DATABASE_URL is not set; skipping live Alembic roundtrip check")

    from alembic import command

    api_root = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(api_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(api_root / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", test_db_url)

    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")
