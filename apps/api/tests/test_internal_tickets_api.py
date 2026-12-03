"""Tests for M03 Internal Ticket Management, workflow state machine, and visibility isolation."""

import uuid
from collections.abc import Generator
from datetime import timedelta

import app.models  # noqa: F401
import pytest
from app.api.dependencies import get_app_settings, get_db
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.main import create_app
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
from app.services.auth import set_user_password
from app.services.identity import assign_global_internal_role, create_user
from app.services.membership import create_organization_membership
from app.services.organization import create_organization
from app.services.role_catalog import seed_role_and_permission_catalog
from app.services.support_access import (
    grant_internal_support_access,
    revoke_internal_support_access,
)
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def internal_settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        cors_origins="http://localhost:5173",
        log_level="INFO",
        argon2_time_cost=2,
        argon2_memory_cost_kib=19456,
        argon2_parallelism=1,
        session_cookie_secure=False,
        session_cookie_samesite="lax",
        auth_csrf_secret="test-csrf-secret-value-at-least-32-chars",
    )


@pytest.fixture
def internal_engine() -> Generator[Engine, None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def session_factory(internal_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=internal_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


@pytest.fixture
def db_session(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    with session_factory() as session:
        seed_role_and_permission_catalog(session)
        yield session


@pytest.fixture
def client(
    session_factory: sessionmaker[Session],
    internal_settings: Settings,
) -> Generator[TestClient, None, None]:
    get_settings.cache_clear()
    app = create_app(settings_override=internal_settings)

    def _override_db() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: internal_settings
    with TestClient(app) as test_client:
        yield test_client


def _create_customer_with_org(
    db: Session,
    settings: Settings,
    *,
    email: str,
    org_name: str,
    org_slug: str,
):
    org = create_organization(
        db,
        OrganizationCreateInput(name=org_name, slug=org_slug, status=OrganizationStatus.ACTIVE),
    )
    user = create_user(
        db,
        UserCreateInput(
            email=email,
            display_name=email.split("@")[0],
            account_type=AccountType.CUSTOMER,
            status=AccountStatus.ACTIVE,
        ),
    )
    set_user_password(db, user=user, plain_password="StrongPassword!123", settings=settings)
    create_organization_membership(
        db,
        MembershipCreateInput(
            organization_id=org.id,
            user_id=user.id,
            role_key=RoleKey.CUSTOMER_USER,
            status=MembershipStatus.ACTIVE,
        ),
    )
    db.commit()
    return org, user


def _create_internal_user(
    db: Session,
    settings: Settings,
    *,
    email: str,
    display_name: str,
    role_key: RoleKey,
    status: AccountStatus = AccountStatus.ACTIVE,
):
    user = create_user(
        db,
        UserCreateInput(
            email=email,
            display_name=display_name,
            account_type=AccountType.INTERNAL,
            status=status,
        ),
    )
    set_user_password(db, user=user, plain_password="StrongPassword!123", settings=settings)
    assign_global_internal_role(
        db,
        GlobalRoleAssignmentInput(user_id=user.id, role_key=role_key),
    )
    db.commit()
    return user


def _login_and_get_csrf(client: TestClient, email: str) -> tuple[dict[str, object], str]:
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword!123"},
    )
    assert login_resp.status_code == 200
    csrf_resp = client.get("/api/v1/auth/csrf")
    assert csrf_resp.status_code == 200
    return login_resp.json(), csrf_resp.json()["csrf_token"]


def _create_ticket_as_customer(
    client: TestClient,
    customer_email: str,
    org_id: uuid.UUID,
    *,
    title: str = "Production API timeout",
) -> dict[str, object]:
    _, csrf = _login_and_get_csrf(client, customer_email)
    resp = client.post(
        f"/api/v1/organizations/{org_id}/tickets",
        json={
            "title": title,
            "description": "Requests to /ingest time out after 30 seconds.",
            "product_service": "Telemetry Ingest",
            "category": "performance",
            "impact": "high",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 201
    return resp.json()


def test_customer_cannot_access_any_internal_ticket_endpoint(
    client: TestClient,
    db_session: Session,
    internal_settings: Settings,
) -> None:
    org, customer = _create_customer_with_org(
        db_session,
        internal_settings,
        email="cust@acme.test",
        org_name="Acme Corp",
        org_slug="acme-corp",
    )
    ticket = _create_ticket_as_customer(client, customer.email, org.id)
    ticket_id = ticket["id"]
    _, csrf = _login_and_get_csrf(client, customer.email)

    assert client.get("/api/v1/internal/tickets").status_code == 403
    assert client.get("/api/v1/internal/assignees").status_code == 403
    assert client.get(f"/api/v1/internal/tickets/{ticket_id}").status_code == 403
    assert client.get(f"/api/v1/internal/tickets/{ticket_id}/activity").status_code == 403
    assert (
        client.patch(
            f"/api/v1/internal/tickets/{ticket_id}/assignment",
            json={"assigned_engineer_user_id": None},
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/internal/tickets/{ticket_id}/status",
            json={"status": "open"},
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/internal/tickets/{ticket_id}/priority",
            json={"priority": "urgent"},
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/internal/tickets/{ticket_id}/messages",
            json={"visibility": "internal_note", "body": "Attempted internal note"},
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 403
    )


def test_support_grant_scope_revocation_expiry_and_cross_org_isolation(
    client: TestClient,
    db_session: Session,
    internal_settings: Settings,
) -> None:
    org_a, cust_a = _create_customer_with_org(
        db_session,
        internal_settings,
        email="a@orga.test",
        org_name="Org Alpha",
        org_slug="org-alpha",
    )
    org_b, cust_b = _create_customer_with_org(
        db_session,
        internal_settings,
        email="b@orgb.test",
        org_name="Org Beta",
        org_slug="org-beta",
    )
    ticket_a = _create_ticket_as_customer(client, cust_a.email, org_a.id, title="Alpha issue")
    ticket_b = _create_ticket_as_customer(client, cust_b.email, org_b.id, title="Beta issue")

    pse = _create_internal_user(
        db_session,
        internal_settings,
        email="pse@nexttrace.test",
        display_name="Priya PSE",
        role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )
    manager = _create_internal_user(
        db_session,
        internal_settings,
        email="mgr@nexttrace.test",
        display_name="Marcus Manager",
        role_key=RoleKey.SUPPORT_MANAGER,
    )

    # Without any grant: queue is empty, org filter -> 403, direct ticket -> 403
    login_data, pse_csrf = _login_and_get_csrf(client, pse.email)
    assert login_data["support_organizations"] == []
    assert "support.tickets.manage" in login_data["permissions"]
    assert client.get("/api/v1/internal/tickets").json()["total"] == 0
    assert client.get(f"/api/v1/internal/tickets?organization_id={org_a.id}").status_code == 403
    assert client.get(f"/api/v1/internal/tickets/{ticket_a['id']}").status_code == 403

    # Grant access ONLY to Org Alpha
    grant_a = grant_internal_support_access(
        db_session,
        organization_id=org_a.id,
        target_user_id=pse.id,
        granted_by_user_id=manager.id,
        reason="Investigate Alpha timeout",
        expires_at=utc_now() + timedelta(hours=2),
    )
    db_session.commit()

    me_data = client.get("/api/v1/auth/me").json()
    assert len(me_data["support_organizations"]) == 1
    assert me_data["support_organizations"][0]["id"] == str(org_a.id)

    queue = client.get("/api/v1/internal/tickets").json()
    assert queue["total"] == 1
    assert queue["items"][0]["id"] == ticket_a["id"]

    # Org Beta ticket returns 404 (does not disclose existence)
    assert client.get(f"/api/v1/internal/tickets/{ticket_b['id']}").status_code == 404
    assert client.get(f"/api/v1/internal/tickets?organization_id={org_b.id}").status_code == 403

    # Revoke grant -> 403
    revoke_internal_support_access(
        db_session,
        grant_id=grant_a.id,
        revoked_by_user_id=manager.id,
    )
    db_session.commit()
    assert client.get(f"/api/v1/internal/tickets/{ticket_a['id']}").status_code == 403
    assert (
        client.patch(
            f"/api/v1/internal/tickets/{ticket_a['id']}/priority",
            json={"priority": "high"},
            headers={"X-CSRF-Token": pse_csrf},
        ).status_code
        == 403
    )

    # Expired grant -> 403
    expired = grant_internal_support_access(
        db_session,
        organization_id=org_a.id,
        target_user_id=pse.id,
        granted_by_user_id=manager.id,
        reason="Expired",
        expires_at=utc_now() + timedelta(hours=1),
    )
    expired.expires_at = utc_now() - timedelta(minutes=1)
    db_session.commit()
    assert client.get(f"/api/v1/internal/tickets/{ticket_a['id']}").status_code == 403


def test_assignment_status_transitions_priority_and_message_visibility(
    client: TestClient,
    db_session: Session,
    internal_settings: Settings,
) -> None:
    org, customer = _create_customer_with_org(
        db_session,
        internal_settings,
        email="cust@workflow.test",
        org_name="Workflow Org",
        org_slug="workflow-org",
    )
    ticket = _create_ticket_as_customer(client, customer.email, org.id)
    ticket_id = ticket["id"]

    pse = _create_internal_user(
        db_session,
        internal_settings,
        email="pse@workflow.test",
        display_name="Priya PSE",
        role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )
    inactive_pse = _create_internal_user(
        db_session,
        internal_settings,
        email="inactive@workflow.test",
        display_name="Inactive PSE",
        role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
        status=AccountStatus.DISABLED,
    )
    manager = _create_internal_user(
        db_session,
        internal_settings,
        email="mgr@workflow.test",
        display_name="Marcus Manager",
        role_key=RoleKey.SUPPORT_MANAGER,
    )
    platform_admin = _create_internal_user(
        db_session,
        internal_settings,
        email="admin@workflow.test",
        display_name="Pat Admin",
        role_key=RoleKey.PLATFORM_ADMIN,
    )

    for internal_user in (pse, manager):
        grant_internal_support_access(
            db_session,
            organization_id=org.id,
            target_user_id=internal_user.id,
            granted_by_user_id=platform_admin.id,
            reason="M03 workflow test",
            expires_at=utc_now() + timedelta(hours=4),
        )
    db_session.commit()

    _, pse_csrf = _login_and_get_csrf(client, pse.email)

    # CSRF required on mutations
    assert (
        client.patch(
            f"/api/v1/internal/tickets/{ticket_id}/priority",
            json={"priority": "urgent"},
        ).status_code
        == 403
    )

    # Extra client-supplied fields rejected (422)
    assert (
        client.patch(
            f"/api/v1/internal/tickets/{ticket_id}/priority",
            json={"priority": "urgent", "organization_id": str(org.id)},
            headers={"X-CSRF-Token": pse_csrf},
        ).status_code
        == 422
    )

    # Reject assigning customer, inactive internal user, or platform_admin without support role
    for invalid_target in (customer.id, inactive_pse.id, platform_admin.id, uuid.uuid4()):
        resp = client.patch(
            f"/api/v1/internal/tickets/{ticket_id}/assignment",
            json={"assigned_engineer_user_id": str(invalid_target)},
            headers={"X-CSRF-Token": pse_csrf},
        )
        assert resp.status_code == 422

    # Assign active PSE
    assigned = client.patch(
        f"/api/v1/internal/tickets/{ticket_id}/assignment",
        json={"assigned_engineer_user_id": str(pse.id)},
        headers={"X-CSRF-Token": pse_csrf},
    )
    assert assigned.status_code == 200
    assert assigned.json()["assigned_engineer_display_name"] == "Priya PSE"

    # Update priority
    prio = client.patch(
        f"/api/v1/internal/tickets/{ticket_id}/priority",
        json={"priority": "urgent"},
        headers={"X-CSRF-Token": pse_csrf},
    )
    assert prio.status_code == 200
    assert prio.json()["priority"] == "urgent"

    # Invalid status transition (new -> resolved) rejected
    bad_status = client.patch(
        f"/api/v1/internal/tickets/{ticket_id}/status",
        json={"status": "resolved"},
        headers={"X-CSRF-Token": pse_csrf},
    )
    assert bad_status.status_code == 422

    # Valid transitions: new -> open -> in_progress -> resolved -> closed
    for next_st in ("open", "in_progress", "resolved", "closed"):
        ok_status = client.patch(
            f"/api/v1/internal/tickets/{ticket_id}/status",
            json={"status": next_st},
            headers={"X-CSRF-Token": pse_csrf},
        )
        assert ok_status.status_code == 200
        assert ok_status.json()["status"] == next_st

    # PSE cannot reopen CLOSED ticket (403); Support Manager CAN (200)
    pse_reopen = client.patch(
        f"/api/v1/internal/tickets/{ticket_id}/status",
        json={"status": "open"},
        headers={"X-CSRF-Token": pse_csrf},
    )
    assert pse_reopen.status_code == 403

    _, mgr_csrf = _login_and_get_csrf(client, manager.email)
    mgr_reopen = client.patch(
        f"/api/v1/internal/tickets/{ticket_id}/status",
        json={"status": "open"},
        headers={"X-CSRF-Token": mgr_csrf},
    )
    assert mgr_reopen.status_code == 200
    assert mgr_reopen.json()["status"] == "open"

    # Add internal note AND customer reply
    _, pse_csrf = _login_and_get_csrf(client, pse.email)
    note_resp = client.post(
        f"/api/v1/internal/tickets/{ticket_id}/messages",
        json={"visibility": "internal_note", "body": "SECRET_INTERNAL_STACKTRACE_FINDING"},
        headers={"X-CSRF-Token": pse_csrf},
    )
    assert note_resp.status_code == 201
    assert note_resp.json()["visibility"] == "internal_note"

    reply_resp = client.post(
        f"/api/v1/internal/tickets/{ticket_id}/messages",
        json={"visibility": "customer_reply", "body": "We deployed a fix; please verify."},
        headers={"X-CSRF-Token": pse_csrf},
    )
    assert reply_resp.status_code == 201
    assert reply_resp.json()["visibility"] == "customer_reply"

    # Internal activity includes all events
    act_resp = client.get(f"/api/v1/internal/tickets/{ticket_id}/activity")
    assert act_resp.status_code == 200
    event_types = [e["event_type"] for e in act_resp.json()["items"]]
    assert "ticket_assigned" in event_types
    assert "priority_changed" in event_types
    assert "internal_note_added" in event_types
    assert "customer_reply_added" in event_types
    assert "ticket_reopened" in event_types

    # Customer detail NEVER sees internal note, internal events, or priority
    _login_and_get_csrf(client, customer.email)
    cust_detail = client.get(f"/api/v1/organizations/{org.id}/tickets/{ticket_id}")
    assert cust_detail.status_code == 200
    cust_body = cust_detail.json()
    assert "SECRET_INTERNAL_STACKTRACE_FINDING" not in str(cust_body)
    assert "priority" not in cust_body
    assert len(cust_body["customer_replies"]) == 1
    assert cust_body["customer_replies"][0]["body"] == "We deployed a fix; please verify."
    assert "author_user_id" not in cust_body["customer_replies"][0]
