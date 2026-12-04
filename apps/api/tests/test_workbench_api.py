"""Tests for M04 PSE Workbench views, server-side filters, summary counts, and isolation."""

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
from app.models.ticket import Ticket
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
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def wb_settings() -> Settings:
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
def wb_engine() -> Generator[Engine, None, None]:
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
def session_factory(wb_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=wb_engine,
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
    wb_settings: Settings,
) -> Generator[TestClient, None, None]:
    get_settings.cache_clear()
    app = create_app(settings_override=wb_settings)

    def _override_db() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: wb_settings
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
):
    user = create_user(
        db,
        UserCreateInput(
            email=email,
            display_name=display_name,
            account_type=AccountType.INTERNAL,
            status=AccountStatus.ACTIVE,
        ),
    )
    set_user_password(db, user=user, plain_password="StrongPassword!123", settings=settings)
    assign_global_internal_role(
        db,
        GlobalRoleAssignmentInput(user_id=user.id, role_key=role_key),
    )
    db.commit()
    return user


def _login_and_get_csrf(client: TestClient, email: str) -> str:
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword!123"},
    )
    assert login_resp.status_code == 200
    csrf_resp = client.get("/api/v1/auth/csrf")
    assert csrf_resp.status_code == 200
    return csrf_resp.json()["csrf_token"]


def _create_ticket(
    client: TestClient,
    customer_email: str,
    org_id: uuid.UUID,
    *,
    title: str,
    product_service: str = "Identity Gateway",
) -> str:
    csrf = _login_and_get_csrf(client, customer_email)
    resp = client.post(
        f"/api/v1/organizations/{org_id}/tickets",
        json={
            "title": title,
            "description": "Detailed reproduction steps for engineering triage.",
            "product_service": product_service,
            "category": "bug",
            "impact": "high",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 201
    return str(resp.json()["id"])


def test_workbench_views_impersonation_prevention_and_scope_enforcement(
    client: TestClient,
    db_session: Session,
    wb_settings: Settings,
) -> None:
    org_a, cust_a = _create_customer_with_org(
        db_session,
        wb_settings,
        email="a@wb.test",
        org_name="Alpha Corp",
        org_slug="alpha-corp",
    )
    org_b, cust_b = _create_customer_with_org(
        db_session,
        wb_settings,
        email="b@wb.test",
        org_name="Beta Corp",
        org_slug="beta-corp",
    )
    org_c, cust_c = _create_customer_with_org(
        db_session,
        wb_settings,
        email="c@wb.test",
        org_name="Gamma Corp",
        org_slug="gamma-corp",
    )

    t1 = _create_ticket(
        client,
        cust_a.email,
        org_a.id,
        title="Alpha SSO failure",
        product_service="Identity Gateway",
    )
    t2 = _create_ticket(
        client,
        cust_b.email,
        org_b.id,
        title="Beta ingest lag",
        product_service="Telemetry Ingest",
    )
    t3 = _create_ticket(
        client,
        cust_b.email,
        org_b.id,
        title="Beta waiting reply",
        product_service="Telemetry Ingest",
    )
    t4 = _create_ticket(
        client,
        cust_c.email,
        org_c.id,
        title="Gamma secret ticket",
        product_service="Billing",
    )

    pse1 = _create_internal_user(
        db_session,
        wb_settings,
        email="pse1@nexttrace.test",
        display_name="Priya PSE",
        role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )
    pse2 = _create_internal_user(
        db_session,
        wb_settings,
        email="pse2@nexttrace.test",
        display_name="Devon PSE",
        role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )
    admin = _create_internal_user(
        db_session,
        wb_settings,
        email="admin@nexttrace.test",
        display_name="Pat Admin",
        role_key=RoleKey.PLATFORM_ADMIN,
    )

    # Grant pse1 access ONLY to Org A and Org B (NOT Org C)
    grant_a = grant_internal_support_access(
        db_session,
        organization_id=org_a.id,
        target_user_id=pse1.id,
        granted_by_user_id=admin.id,
        reason="Alpha triage",
        expires_at=utc_now() + timedelta(hours=4),
    )
    grant_internal_support_access(
        db_session,
        organization_id=org_b.id,
        target_user_id=pse1.id,
        granted_by_user_id=admin.id,
        reason="Beta triage",
        expires_at=utc_now() + timedelta(hours=4),
    )
    db_session.commit()

    # Assign t1 to pse1, t2 to pse2, t3 unassigned & waiting_on_customer
    csrf1 = _login_and_get_csrf(client, pse1.email)
    assert (
        client.patch(
            f"/api/v1/internal/tickets/{t1}/assignment",
            json={"assigned_engineer_user_id": str(pse1.id)},
            headers={"X-CSRF-Token": csrf1},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/internal/tickets/{t2}/assignment",
            json={"assigned_engineer_user_id": str(pse2.id)},
            headers={"X-CSRF-Token": csrf1},
        ).status_code
        == 200
    )
    for st in ("open", "in_progress", "waiting_on_customer"):
        assert (
            client.patch(
                f"/api/v1/internal/tickets/{t3}/status",
                json={"status": st},
                headers={"X-CSRF-Token": csrf1},
            ).status_code
            == 200
        )

    # Adjust updated_at on t1 to be older than 24h to verify recently_updated_24h_count & ordering
    t1_row = db_session.scalar(select(Ticket).where(Ticket.id == uuid.UUID(t1)))
    assert t1_row is not None
    t1_row.updated_at = utc_now() - timedelta(hours=30)
    db_session.commit()

    # 1. Summary counts reflect only Org A + Org B (excludes Org C t4)
    summary = client.get("/api/v1/internal/workbench/summary")
    assert summary.status_code == 200
    s_body = summary.json()
    assert s_body == {
        "my_queue_count": 1,
        "team_queue_count": 3,
        "unassigned_count": 1,
        "waiting_on_customer_count": 1,
        "recently_updated_24h_count": 2,
    }

    # 2. My Queue ignores browser-supplied assigned_engineer_user_id impersonation
    my_q = client.get(
        f"/api/v1/internal/tickets?view=my_queue&assigned_engineer_user_id={pse2.id}"
    ).json()
    assert my_q["total"] == 1
    assert my_q["items"][0]["id"] == t1

    # 3. Team Queue excludes Org C
    team_q = client.get("/api/v1/internal/tickets?view=team_queue").json()
    assert team_q["total"] == 3
    assert t4 not in [item["id"] for item in team_q["items"]]
    # Ensure no sensitive email fields appear in queue response
    assert "a@wb.test" not in str(team_q)
    assert "pse1@nexttrace.test" not in str(team_q)

    # 4. Unassigned view excludes assigned tickets
    unassigned_q = client.get("/api/v1/internal/tickets?view=unassigned").json()
    assert unassigned_q["total"] == 1
    assert unassigned_q["items"][0]["id"] == t3

    # 5. Waiting on customer view
    waiting_q = client.get("/api/v1/internal/tickets?view=waiting_on_customer").json()
    assert waiting_q["total"] == 1
    assert waiting_q["items"][0]["id"] == t3

    # 6. Recently Updated ordering is deterministic (t1 is oldest, so appears last)
    recent_q = client.get("/api/v1/internal/tickets?view=recently_updated").json()
    assert recent_q["items"][-1]["id"] == t1

    # 7. Organization filter cannot escape support scope (Org C -> 403)
    assert client.get(f"/api/v1/internal/tickets?organization_id={org_c.id}").status_code == 403

    # 8. Product & search parameterization (SQL injection-like string is safely parameterized)
    prod_q = client.get("/api/v1/internal/tickets?product_service=Telemetry").json()
    assert prod_q["total"] == 2
    sqli_q = client.get("/api/v1/internal/tickets?search=%27%20OR%201=1--").json()
    assert sqli_q["total"] == 0

    # 9. Pagination bounds enforced
    assert client.get("/api/v1/internal/tickets?limit=101").status_code == 422
    assert client.get("/api/v1/internal/tickets?offset=-1").status_code == 422

    # 10. Context aggregation counts on detail
    detail = client.get(f"/api/v1/internal/tickets/{t1}").json()
    assert detail["customer_replies_count"] == 0
    assert detail["internal_notes_count"] == 0

    # 11. Revoked grant removes Org A from summary and denies Org A filter
    revoke_internal_support_access(
        db_session,
        grant_id=grant_a.id,
        revoked_by_user_id=admin.id,
    )
    db_session.commit()
    assert client.get(f"/api/v1/internal/tickets?organization_id={org_a.id}").status_code == 403
    assert client.get("/api/v1/internal/workbench/summary").json()["team_queue_count"] == 2

    # 12. Customer cannot access workbench summary or queue
    _login_and_get_csrf(client, cust_a.email)
    assert client.get("/api/v1/internal/workbench/summary").status_code == 403
    assert client.get("/api/v1/internal/tickets?view=my_queue").status_code == 403
