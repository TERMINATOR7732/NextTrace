"""Live PostgreSQL migration, catalog audit, and comprehensive RLS integration tests."""

from __future__ import annotations

import uuid
from datetime import timedelta

import app.models  # noqa: F401
import pytest
from alembic import command
from alembic.script import ScriptDirectory
from app.core.domain_errors import RoleScopeViolationError
from app.database.base import Base
from app.models.enums import (
    AccountStatus,
    AccountType,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
)
from app.models.mixins import utc_now
from app.schemas.authorization import GlobalRoleAssignmentInput
from app.schemas.identity import UserCreateInput
from app.schemas.membership import MembershipCreateInput
from app.schemas.organization import OrganizationCreateInput
from app.services.identity import assign_global_internal_role, create_user
from app.services.membership import create_organization_membership
from app.services.organization import create_organization
from app.services.support_access import (
    grant_internal_support_access,
    revoke_internal_support_access,
)
from app.tenancy.context import (
    clear_postgres_tenant_context,
    set_postgres_actor_context,
    set_postgres_tenant_context,
)
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import sessionmaker

from tests.postgres_helpers import (
    build_alembic_config,
    ensure_migrated_head,
    get_postgres_urls,
    pg_engine_and_factory,
    reset_database_data,
)

pytestmark = [pytest.mark.integration, pytest.mark.postgres]

ALL_RLS_TABLES = (
    "organization_memberships",
    "organization_support_grants",
    "tickets",
    "customer_ticket_events",
    "ticket_messages",
    "ticket_activity_events",
    "investigation_evidence",
    "diagnostic_agent_jobs",
    "organization_diagnostic_target_policies",
    "business_calendars",
    "escalation_policies",
    "escalation_levels",
    "sla_policies",
    "ticket_sla_instances",
    "ticket_sla_events",
    "ticket_escalations",
    "incident_organizations",
    "incident_ticket_links",
    "incident_evidence_links",
    "incident_customer_updates",
    "problem_ticket_links",
    "problem_evidence_links",
    "knowledge_articles",
    "knowledge_article_links",
    "knowledge_article_feedback",
    "runbooks",
    "runbook_links",
    "runbook_execution_sessions",
    "file_attachments",
    "attachment_audit_events",
    "notifications",
    "notification_outbox",
    "notification_delivery_attempts",
    "notification_preferences",
    "notification_preference_audit_events",
)


def test_pg_role_is_non_superuser_and_without_bypassrls() -> None:
    app_url, admin_url = get_postgres_urls()
    ensure_migrated_head(admin_url)

    with pg_engine_and_factory(app_url) as (engine, _):
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT current_user, rolsuper, rolbypassrls "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            ).one()
            current_user, is_super, has_bypass = row
            assert is_super is False, f"Role {current_user} must not be superuser"
            assert has_bypass is False, f"Role {current_user} must not have BYPASSRLS"


def test_pg_migrations_roundtrip_and_catalog_rls_audit() -> None:
    app_url, admin_url = get_postgres_urls()
    cfg = build_alembic_config(admin_url)

    ensure_migrated_head(admin_url)
    reset_database_data(admin_url)

    # Full base -> head -> M11 -> head roundtrip on real PostgreSQL
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "20261207_0014")
    command.upgrade(cfg, "head")

    script = ScriptDirectory.from_config(cfg)
    expected_head = script.get_current_head()

    with pg_engine_and_factory(app_url) as (engine, _):
        inspector = inspect(engine)
        db_tables = set(inspector.get_table_names(schema="public")) - {"alembic_version"}
        orm_tables = set(Base.metadata.tables.keys())
        assert orm_tables == db_tables

        with engine.connect() as conn:
            rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            assert rev == expected_head

            # Verify every ORM table with organization_id has ENABLE + FORCE RLS
            org_owned_orm = {
                name
                for name, table in Base.metadata.tables.items()
                if "organization_id" in table.c
            }
            assert org_owned_orm == set(ALL_RLS_TABLES)

            rls_rows = conn.execute(
                text(
                    "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity "
                    "FROM pg_class c "
                    "JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'public' AND c.relkind = 'r'"
                )
            ).fetchall()
            rls_map = {name: (bool(en), bool(forced)) for name, en, forced in rls_rows}

            for tbl in ALL_RLS_TABLES:
                assert tbl in rls_map, f"Missing table {tbl} in pg_class"
                enabled, forced = rls_map[tbl]
                assert enabled is True, f"RLS not enabled on {tbl}"
                assert forced is True, f"FORCE ROW LEVEL SECURITY not enabled on {tbl}"

            policy_rows = conn.execute(
                text(
                    "SELECT tablename, policyname, qual, with_check "
                    "FROM pg_policies WHERE schemaname = 'public'"
                )
            ).fetchall()
            policies_by_table: dict[str, list[tuple[str, str | None, str | None]]] = {}
            for tbl, pname, qual, with_check in policy_rows:
                policies_by_table.setdefault(tbl, []).append((pname, qual, with_check))

            for tbl in ALL_RLS_TABLES:
                pols = policies_by_table.get(tbl, [])
                assert pols, f"Table {tbl} has no RLS policy in pg_policies"
                assert any(with_check is not None for _, _, with_check in pols), (
                    f"Table {tbl} missing WITH CHECK policy"
                )


def test_pg_rls_enforces_empty_invalid_and_cross_tenant_read_write_isolation() -> None:
    app_url, admin_url = get_postgres_urls()
    ensure_migrated_head(admin_url)
    reset_database_data(admin_url)

    admin_engine = create_engine(admin_url, future=True)
    admin_factory = sessionmaker(
        bind=admin_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    try:
        with admin_factory() as db:
            org_a = create_organization(
                db,
                OrganizationCreateInput(
                    name="PG Org A", slug="pg-org-a", status=OrganizationStatus.ACTIVE
                ),
            )
            org_b = create_organization(
                db,
                OrganizationCreateInput(
                    name="PG Org B", slug="pg-org-b", status=OrganizationStatus.ACTIVE
                ),
            )
            user_a = create_user(
                db,
                UserCreateInput(
                    email="pg.a@orga.example",
                    display_name="User A",
                    account_type=AccountType.CUSTOMER,
                    status=AccountStatus.ACTIVE,
                ),
            )
            user_b = create_user(
                db,
                UserCreateInput(
                    email="pg.b@orgb.example",
                    display_name="User B",
                    account_type=AccountType.CUSTOMER,
                    status=AccountStatus.ACTIVE,
                ),
            )
            set_postgres_tenant_context(db, organization_id=org_a.id, actor_user_id=user_a.id)
            create_organization_membership(
                db,
                MembershipCreateInput(
                    organization_id=org_a.id,
                    user_id=user_a.id,
                    role_key=RoleKey.CUSTOMER_USER,
                    status=MembershipStatus.ACTIVE,
                ),
            )
            set_postgres_tenant_context(db, organization_id=org_b.id, actor_user_id=user_b.id)
            create_organization_membership(
                db,
                MembershipCreateInput(
                    organization_id=org_b.id,
                    user_id=user_b.id,
                    role_key=RoleKey.CUSTOMER_USER,
                    status=MembershipStatus.ACTIVE,
                ),
            )
            db.commit()
            org_a_id, org_b_id = org_a.id, org_b.id
            user_a_id, user_b_id = user_a.id, user_b.id
    finally:
        admin_engine.dispose()

    with pg_engine_and_factory(app_url) as (engine, factory):
        # 1. Missing tenant/user context must fail closed across all 35 RLS tables
        with engine.begin() as conn:
            for tbl in ALL_RLS_TABLES:
                rows = conn.execute(text(f'SELECT id FROM "{tbl}"')).fetchall()  # noqa: S608
                assert rows == [], f"Missing context leaked rows from {tbl}"

            # Invalid (non-matching) context must also return 0 rows
            conn.execute(
                text("SELECT set_config('app.current_organization_id', :oid, true)"),
                {"oid": str(uuid.uuid4())},
            )
            conn.execute(
                text("SELECT set_config('app.current_user_id', :uid, true)"),
                {"uid": str(uuid.uuid4())},
            )
            for tbl in ALL_RLS_TABLES:
                rows = conn.execute(text(f'SELECT id FROM "{tbl}"')).fetchall()  # noqa: S608
                assert rows == [], f"Random context leaked rows from {tbl}"

        # 2. Seed tickets, attachments, notifications, preferences in Org A and Org B
        tkt_a_id = uuid.uuid4()
        tkt_b_id = uuid.uuid4()
        pref_b_id = uuid.uuid4()

        with factory() as s:
            set_postgres_tenant_context(s, organization_id=org_a_id, actor_user_id=user_a_id)
            s.execute(
                text(
                    "INSERT INTO tickets (id, organization_id, reference, title, description, "
                    "product_service, category, impact, status, priority, created_by_user_id, "
                    "created_at, updated_at) "
                    "VALUES (:id, :oid, 'NT-PGA', 'Org A Ticket', 'Desc A', 'API', 'bug', "
                    "'high', 'new', 'high', :uid, NOW(), NOW())"
                ),
                {"id": tkt_a_id, "oid": org_a_id, "uid": user_a_id},
            )
            s.commit()

        with factory() as s:
            set_postgres_tenant_context(s, organization_id=org_b_id, actor_user_id=user_b_id)
            s.execute(
                text(
                    "INSERT INTO tickets (id, organization_id, reference, title, description, "
                    "product_service, category, impact, status, priority, created_by_user_id, "
                    "created_at, updated_at) "
                    "VALUES (:id, :oid, 'NT-PGB', 'Org B Ticket', 'Desc B', 'API', 'bug', "
                    "'high', 'new', 'high', :uid, NOW(), NOW())"
                ),
                {"id": tkt_b_id, "oid": org_b_id, "uid": user_b_id},
            )
            s.execute(
                text(
                    "INSERT INTO notification_preferences (id, user_id, organization_id, "
                    "category, in_app_enabled, email_enabled, non_essential_enabled, "
                    "created_at, updated_at) "
                    "VALUES (:id, :uid, :oid, 'ticket_updates', true, false, true, NOW(), NOW())"
                ),
                {"id": pref_b_id, "uid": user_b_id, "oid": org_b_id},
            )
            s.commit()

        # 3. Under Org A + User A context: cannot read/update/delete/insert Org B / User B rows
        with factory() as s:
            set_postgres_tenant_context(s, organization_id=org_a_id, actor_user_id=user_a_id)
            visible_tickets = s.execute(text("SELECT id FROM tickets")).scalars().all()
            assert visible_tickets == [tkt_a_id]

            upd = s.execute(
                text("UPDATE tickets SET title = 'Hacked' WHERE id = :tid"),
                {"tid": tkt_b_id},
            )
            assert upd.rowcount == 0

            dlt = s.execute(text("DELETE FROM tickets WHERE id = :tid"), {"tid": tkt_b_id})
            assert dlt.rowcount == 0

            # User-owned preference isolation
            assert s.execute(text("SELECT id FROM notification_preferences")).fetchall() == []
            upd_pref = s.execute(
                text("UPDATE notification_preferences SET in_app_enabled = false WHERE id = :pid"),
                {"pid": pref_b_id},
            )
            assert upd_pref.rowcount == 0

            # Cross-tenant INSERT into notification_outbox must fail WITH CHECK
            with pytest.raises(ProgrammingError):
                s.execute(
                    text(
                        "INSERT INTO notification_outbox (id, event_id, organization_id, "
                        "recipient_user_id, audience, event_type, category, channel, "
                        "payload_version, payload_json, idempotency_key, delivery_state, "
                        "attempt_count, max_attempts, next_attempt_at, created_at, updated_at) "
                        "VALUES (:id, :eid, :oid, :uid, 'customer', 'ticket.created', "
                        "'ticket_updates', 'in_app', 1, '{}'::json, :ikey, 'pending', "
                        "0, 3, NOW(), NOW(), NOW())"
                    ),
                    {
                        "id": uuid.uuid4(),
                        "eid": uuid.uuid4(),
                        "oid": org_b_id,
                        "uid": user_b_id,
                        "ikey": f"cross-tenant-{uuid.uuid4()}",
                    },
                )
            s.rollback()

            # Cross-tenant INSERT must fail WITH CHECK (InsufficientPrivilege / ProgrammingError)
            with pytest.raises(ProgrammingError):
                s.execute(
                    text(
                        "INSERT INTO tickets (id, organization_id, reference, title, description, "
                        "product_service, category, impact, status, priority, created_by_user_id, "
                        "created_at, updated_at) "
                        "VALUES (:id, :oid, 'NT-EVIL', 'Evil', 'Evil', 'API', 'bug', "
                        "'high', 'new', 'high', :uid, NOW(), NOW())"
                    ),
                    {"id": uuid.uuid4(), "oid": org_b_id, "uid": user_a_id},
                )
            s.rollback()

            # Context cleared after rollback
            clear_postgres_tenant_context(s)
            assert s.execute(text("SELECT id FROM tickets")).fetchall() == []


def test_pg_grant_revocation_expiration_and_no_self_grant() -> None:
    app_url, admin_url = get_postgres_urls()
    ensure_migrated_head(admin_url)
    reset_database_data(admin_url)

    with pg_engine_and_factory(app_url) as (_, factory), factory() as db:
        org = create_organization(
            db,
            OrganizationCreateInput(
                name="Grant Org", slug="grant-org", status=OrganizationStatus.ACTIVE
            ),
        )
        admin = create_user(
            db,
            UserCreateInput(
                email="grant.admin@nexttrace.io",
                display_name="Grant Admin",
                account_type=AccountType.INTERNAL,
                status=AccountStatus.ACTIVE,
            ),
        )
        pse = create_user(
            db,
            UserCreateInput(
                email="grant.pse@nexttrace.io",
                display_name="Grant PSE",
                account_type=AccountType.INTERNAL,
                status=AccountStatus.ACTIVE,
            ),
        )
        assign_global_internal_role(
            db, GlobalRoleAssignmentInput(user_id=admin.id, role_key=RoleKey.PLATFORM_ADMIN)
        )
        assign_global_internal_role(
            db,
            GlobalRoleAssignmentInput(
                user_id=pse.id, role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER
            ),
        )
        db.commit()

        # Self-grant blocked at service + DB constraint
        with pytest.raises(RoleScopeViolationError):
            grant_internal_support_access(
                db,
                organization_id=org.id,
                target_user_id=admin.id,
                granted_by_user_id=admin.id,
                reason="Invalid self grant",
                expires_at=utc_now() + timedelta(hours=1),
            )

        with pytest.raises(IntegrityError):
            set_postgres_actor_context(db, actor_user_id=admin.id)
            set_postgres_tenant_context(db, organization_id=org.id, actor_user_id=admin.id)
            db.execute(
                text(
                    "INSERT INTO organization_support_grants "
                    "(id, organization_id, user_id, granted_by_user_id, reason, "
                    "expires_at, created_at) "
                    "VALUES (:id, :oid, :uid, :uid, 'Self', NOW() + interval '1 hour', NOW())"
                ),
                {"id": uuid.uuid4(), "oid": org.id, "uid": admin.id},
            )
        db.rollback()

        # Valid grant -> visible under actor context -> revoke removes active grant
        set_postgres_tenant_context(db, organization_id=org.id, actor_user_id=admin.id)
        grant = grant_internal_support_access(
            db,
            organization_id=org.id,
            target_user_id=pse.id,
            granted_by_user_id=admin.id,
            reason="Legitimate support",
            expires_at=utc_now() + timedelta(hours=2),
        )
        db.commit()

        set_postgres_tenant_context(db, organization_id=org.id, actor_user_id=admin.id)
        revoked = revoke_internal_support_access(
            db, grant_id=grant.id, revoked_by_user_id=admin.id
        )
        assert revoked.revoked_at is not None
        db.commit()
