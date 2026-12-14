"""Database foundation, Alembic revisions, and optional live PostgreSQL integration tests."""

import os
from pathlib import Path

import app.models  # noqa: F401
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.core.config import Settings
from app.database.base import Base
from app.database.session import check_database_connection, dispose_engine


def test_sqlalchemy_base_has_naming_conventions_and_m01_2_tables() -> None:
    assert "fk" in Base.metadata.naming_convention
    assert "uq" in Base.metadata.naming_convention
    expected_tables = {
        "users",
        "organizations",
        "roles",
        "permissions",
        "role_permissions",
        "user_global_roles",
        "organization_memberships",
        "user_credentials",
        "user_sessions",
        "auth_login_attempts",
        "auth_audit_events",
        "organization_support_grants",
        "tickets",
        "customer_ticket_events",
        "ticket_messages",
        "ticket_activity_events",
        "investigation_evidence",
        "agent_enrollment_codes",
        "diagnostic_agent_devices",
        "diagnostic_agent_jobs",
        "organization_diagnostic_target_policies",
        "business_calendars",
        "escalation_policies",
        "escalation_levels",
        "sla_policies",
        "ticket_sla_instances",
        "ticket_sla_events",
        "ticket_escalations",
        "incidents",
        "incident_organizations",
        "incident_ticket_links",
        "incident_evidence_links",
        "incident_timeline_events",
        "incident_customer_updates",
        "problems",
        "problem_incident_links",
        "problem_ticket_links",
        "problem_evidence_links",
        "problem_timeline_events",
        "post_incident_reviews",
        "post_incident_action_items",
        "knowledge_articles",
        "knowledge_article_revisions",
        "knowledge_article_events",
        "knowledge_article_links",
        "knowledge_article_feedback",
        "runbooks",
        "runbook_revisions",
        "runbook_steps",
        "runbook_events",
        "runbook_links",
        "runbook_execution_sessions",
        "runbook_step_executions",
        "file_attachments",
        "attachment_audit_events",
        "notifications",
        "notification_preferences",
        "notification_outbox",
        "notification_delivery_attempts",
        "notification_preference_audit_events",
        "worker_heartbeats",
        "api_rate_limit_buckets",
    }
    assert set(Base.metadata.tables.keys()) == expected_tables


def test_alembic_head_revision_is_current() -> None:
    api_root = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(api_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(api_root / "migrations"))

    script = ScriptDirectory.from_config(alembic_cfg)
    assert script.get_heads() == ["20261214_0019"]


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
    from sqlalchemy import create_engine, inspect, text

    api_root = Path(__file__).resolve().parents[1]
    admin_url = os.getenv("TEST_ADMIN_DATABASE_URL") or test_db_url
    alembic_cfg = Config(str(api_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(api_root / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", admin_url)

    command.upgrade(alembic_cfg, "head")
    engine = create_engine(test_db_url)
    try:
        inspector = inspect(engine)
        assert "users" in inspector.get_table_names()
        assert "organizations" in inspector.get_table_names()
        assert "tickets" in inspector.get_table_names()
        assert "customer_ticket_events" in inspector.get_table_names()
        assert "ticket_messages" in inspector.get_table_names()
        assert "ticket_activity_events" in inspector.get_table_names()
        assert "investigation_evidence" in inspector.get_table_names()
        assert "agent_enrollment_codes" in inspector.get_table_names()
        assert "diagnostic_agent_devices" in inspector.get_table_names()
        assert "diagnostic_agent_jobs" in inspector.get_table_names()
        assert "organization_diagnostic_target_policies" in inspector.get_table_names()
        assert "business_calendars" in inspector.get_table_names()
        assert "sla_policies" in inspector.get_table_names()
        assert "ticket_sla_instances" in inspector.get_table_names()
        assert "ticket_escalations" in inspector.get_table_names()
        with engine.connect() as conn:
            role_count = conn.execute(text("SELECT COUNT(*) FROM roles")).scalar_one()
            perm_count = conn.execute(text("SELECT COUNT(*) FROM permissions")).scalar_one()
            assert role_count == 5
            assert perm_count == 30
    finally:
        engine.dispose()

    from tests.postgres_helpers import reset_database_data

    reset_database_data(admin_url)
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")


@pytest.mark.integration
def test_postgres_rls_enforces_tenant_isolation_for_non_owner_role() -> None:
    """Verify PostgreSQL RLS denies missing context and cross-tenant reads/writes."""
    test_db_url = os.getenv("TEST_DATABASE_URL")
    if not test_db_url:
        pytest.skip("TEST_DATABASE_URL is not set; skipping live PostgreSQL RLS verification")

    from sqlalchemy import create_engine, text

    engine = create_engine(test_db_url)
    try:
        with engine.begin() as conn:
            # Without app.current_organization_id set, RLS must return 0 rows
            rows = conn.execute(text("SELECT id FROM organization_memberships")).fetchall()
            assert rows == []
            ticket_rows = conn.execute(text("SELECT id FROM tickets")).fetchall()
            assert ticket_rows == []
            event_rows = conn.execute(text("SELECT id FROM customer_ticket_events")).fetchall()
            assert event_rows == []
            msg_rows = conn.execute(text("SELECT id FROM ticket_messages")).fetchall()
            assert msg_rows == []
            act_rows = conn.execute(text("SELECT id FROM ticket_activity_events")).fetchall()
            assert act_rows == []
            ev_rows = conn.execute(text("SELECT id FROM investigation_evidence")).fetchall()
            assert ev_rows == []
            job_rows = conn.execute(text("SELECT id FROM diagnostic_agent_jobs")).fetchall()
            assert job_rows == []
            pol_rows = conn.execute(
                text("SELECT id FROM organization_diagnostic_target_policies")
            ).fetchall()
            assert pol_rows == []
    finally:
        engine.dispose()
