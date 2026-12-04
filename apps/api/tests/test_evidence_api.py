"""Security and workflow tests for M05 Investigation Evidence and Audit Timeline."""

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
    TicketActivityType,
    TicketActivityVisibility,
)
from app.models.mixins import utc_now
from app.models.ticket import TicketActivityEvent
from app.schemas.authorization import GlobalRoleAssignmentInput
from app.schemas.identity import UserCreateInput
from app.schemas.membership import MembershipCreateInput
from app.schemas.organization import OrganizationCreateInput
from app.services.auth import set_user_password
from app.services.identity import assign_global_internal_role, create_user
from app.services.membership import create_organization_membership
from app.services.organization import create_organization
from app.services.role_catalog import seed_role_and_permission_catalog
from app.services.support_access import grant_internal_support_access
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def ev_settings() -> Settings:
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
def ev_engine() -> Generator[Engine, None, None]:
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
def session_factory(ev_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=ev_engine,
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
    ev_settings: Settings,
) -> Generator[TestClient, None, None]:
    get_settings.cache_clear()
    app = create_app(settings_override=ev_settings)

    def _override_db() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: ev_settings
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
) -> str:
    csrf = _login_and_get_csrf(client, customer_email)
    resp = client.post(
        f"/api/v1/organizations/{org_id}/tickets",
        json={
            "title": title,
            "description": "Production error observed during OIDC login.",
            "product_service": "Identity Gateway",
            "category": "integration",
            "impact": "high",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 201
    return str(resp.json()["id"])


def test_evidence_crud_redaction_timeline_and_security_boundaries(
    client: TestClient,
    db_session: Session,
    ev_settings: Settings,
) -> None:
    org_a, cust_a = _create_customer_with_org(
        db_session,
        ev_settings,
        email="cust_a@ev.test",
        org_name="Alpha Org",
        org_slug="alpha-org",
    )
    org_b, cust_b = _create_customer_with_org(
        db_session,
        ev_settings,
        email="cust_b@ev.test",
        org_name="Beta Org",
        org_slug="beta-org",
    )
    t_a1 = _create_ticket(client, cust_a.email, org_a.id, title="Alpha Ticket 1")
    t_a2 = _create_ticket(client, cust_a.email, org_a.id, title="Alpha Ticket 2")
    t_b1 = _create_ticket(client, cust_b.email, org_b.id, title="Beta Ticket 1")

    pse_granted = _create_internal_user(
        db_session,
        ev_settings,
        email="pse@ev.test",
        display_name="Priya PSE",
        role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )
    pse_nogrant = _create_internal_user(
        db_session,
        ev_settings,
        email="nogrant@ev.test",
        display_name="NoGrant PSE",
        role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )
    admin = _create_internal_user(
        db_session,
        ev_settings,
        email="admin@ev.test",
        display_name="Pat Admin",
        role_key=RoleKey.PLATFORM_ADMIN,
    )

    grant_internal_support_access(
        db_session,
        organization_id=org_a.id,
        target_user_id=pse_granted.id,
        granted_by_user_id=admin.id,
        reason="Investigate Alpha OIDC",
        expires_at=utc_now() + timedelta(hours=4),
    )
    db_session.commit()

    # 1. Customer cannot access any internal evidence or timeline endpoint
    cust_csrf = _login_and_get_csrf(client, cust_a.email)
    assert client.get(f"/api/v1/internal/tickets/{t_a1}/evidence").status_code == 403
    assert (
        client.post(
            f"/api/v1/internal/tickets/{t_a1}/evidence",
            json={
                "category": "observation",
                "title": "Customer attempt",
                "description": "Should be denied",
                "content": "denied",
            },
            headers={"X-CSRF-Token": cust_csrf},
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/internal/tickets/{t_a1}/timeline").status_code == 403

    # 2. PSE without active grant is denied
    _login_and_get_csrf(client, pse_nogrant.email)
    assert client.get(f"/api/v1/internal/tickets/{t_a1}/evidence").status_code == 403
    assert client.get(f"/api/v1/internal/tickets/{t_a1}/timeline").status_code == 403

    # 3. Granted PSE creates evidence with secret-like strings -> redacted on persistence
    pse_csrf = _login_and_get_csrf(client, pse_granted.email)
    create_resp = client.post(
        f"/api/v1/internal/tickets/{t_a1}/evidence",
        json={
            "category": "log_excerpt",
            "classification": "needs_follow_up",
            "title": "Gateway log excerpt",
            "description": "Captured upstream failure details",
            "content": (
                "Authorization: Bearer super_secret_jwt_12345 "
                "db=postgresql://app:TopSecretPass99@db.internal:5432/prod "
                "api_key=sk_live_987654321"
            ),
            "source_reference": "corr-id:998877",
            "metadata": {"region": "eu-west-1"},
        },
        headers={"X-CSRF-Token": pse_csrf},
    )
    assert create_resp.status_code == 201
    ev_body = create_resp.json()
    ev_id = ev_body["id"]
    assert ev_body["visibility"] == "internal_only"
    assert "super_secret_jwt_12345" not in ev_body["content"]
    assert "TopSecretPass99" not in ev_body["content"]
    assert "sk_live_987654321" not in ev_body["content"]

    # 4. List & Get evidence
    list_resp = client.get(f"/api/v1/internal/tickets/{t_a1}/evidence")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    assert client.get(f"/api/v1/internal/tickets/{t_a1}/evidence/{ev_id}").status_code == 200

    # 5. Cross-ticket URL tampering (ev_id belongs to t_a1, requested under t_a2) -> 404
    assert client.get(f"/api/v1/internal/tickets/{t_a2}/evidence/{ev_id}").status_code == 404

    # 6. Cross-org ticket -> 404
    assert client.get(f"/api/v1/internal/tickets/{t_b1}/evidence").status_code == 404

    # 7. Reject client-supplied actor/org/ticket fields & oversized content
    assert (
        client.post(
            f"/api/v1/internal/tickets/{t_a1}/evidence",
            json={
                "category": "observation",
                "title": "Spoof actor",
                "description": "Extra field test",
                "content": "ok",
                "created_by_user_id": str(uuid.uuid4()),
            },
            headers={"X-CSRF-Token": pse_csrf},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/internal/tickets/{t_a1}/evidence",
            json={
                "category": "observation",
                "title": "Oversized content",
                "description": "Exceeds 16384 chars",
                "content": "x" * 16385,
            },
            headers={"X-CSRF-Token": pse_csrf},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/internal/tickets/{t_a1}/evidence/{ev_id}",
            json={"organization_id": str(org_b.id)},
            headers={"X-CSRF-Token": pse_csrf},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/internal/tickets/{t_a1}/evidence/{ev_id}",
            json={"ticket_id": t_a2},
            headers={"X-CSRF-Token": pse_csrf},
        ).status_code
        == 422
    )

    # 8. Update evidence classification -> creates evidence_updated timeline event
    patch_resp = client.patch(
        f"/api/v1/internal/tickets/{t_a1}/evidence/{ev_id}",
        json={"classification": "relevant"},
        headers={"X-CSRF-Token": pse_csrf},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["classification"] == "relevant"

    # 9. Add a system-generated event (actor_user_id=None) and verify timeline pagination & ordering
    db_session.add(
        TicketActivityEvent(
            organization_id=org_a.id,
            ticket_id=uuid.UUID(t_a1),
            actor_user_id=None,
            event_type=TicketActivityType.STATUS_CHANGED.value,
            visibility=TicketActivityVisibility.INTERNAL_ONLY.value,
            summary="System verification check recorded.",
        )
    )
    db_session.commit()

    tl_page1 = client.get(f"/api/v1/internal/tickets/{t_a1}/timeline?limit=2&offset=0").json()
    tl_page2 = client.get(f"/api/v1/internal/tickets/{t_a1}/timeline?limit=2&offset=2").json()
    assert tl_page1["total"] == 4
    assert len(tl_page1["items"]) == 2
    assert len(tl_page2["items"]) == 2
    all_events = tl_page1["items"] + tl_page2["items"]
    assert [e["event_type"] for e in all_events] == [
        "ticket_created",
        "evidence_added",
        "evidence_updated",
        "status_changed",
    ]
    assert all_events[-1]["is_system_event"] is True

    # 10. Customer ticket detail NEVER exposes internal evidence or internal timeline events
    _login_and_get_csrf(client, cust_a.email)
    cust_detail = client.get(f"/api/v1/organizations/{org_a.id}/tickets/{t_a1}")
    assert cust_detail.status_code == 200
    assert "Gateway log excerpt" not in str(cust_detail.json())
    assert "investigation_evidence" not in str(cust_detail.json())

    # 11. Inactive internal user is denied
    pse_granted.status = AccountStatus.SUSPENDED.value
    db_session.commit()
    assert client.get(f"/api/v1/internal/tickets/{t_a1}/evidence").status_code in (401, 403)
