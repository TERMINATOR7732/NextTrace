"""Tests for M02 Customer Portal ticket endpoints, tenant isolation, and auth org context."""

import uuid
from collections.abc import Generator
from datetime import timedelta

import app.models  # noqa: F401
import pytest
from app.api.dependencies import get_app_settings, get_db
from app.core.config import Settings, get_settings
from app.core.domain_errors import DomainValidationError
from app.database.base import Base
from app.main import create_app
from app.models.enums import (
    AccountStatus,
    AccountType,
    CustomerTicketEventType,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
    TicketCategory,
    TicketImpact,
    TicketStatus,
)
from app.models.mixins import utc_now
from app.models.ticket import CustomerTicketEvent, Ticket
from app.repositories.ticket import TicketRepository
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
from app.tenancy import TenantAccessKind, TenantContext
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def ticket_settings() -> Settings:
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
def ticket_engine() -> Generator[Engine, None, None]:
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
def session_factory(ticket_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=ticket_engine,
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
    ticket_settings: Settings,
) -> Generator[TestClient, None, None]:
    get_settings.cache_clear()
    app = create_app(settings_override=ticket_settings)

    def _override_db() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: ticket_settings
    with TestClient(app) as test_client:
        yield test_client


def _create_customer_with_org(
    db: Session,
    settings: Settings,
    *,
    email: str,
    org_name: str,
    org_slug: str,
    role_key: RoleKey = RoleKey.CUSTOMER_USER,
    membership_status: MembershipStatus = MembershipStatus.ACTIVE,
    org_status: OrganizationStatus = OrganizationStatus.ACTIVE,
):
    org = create_organization(
        db,
        OrganizationCreateInput(name=org_name, slug=org_slug, status=org_status),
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
    membership = create_organization_membership(
        db,
        MembershipCreateInput(
            organization_id=org.id,
            user_id=user.id,
            role_key=role_key,
            status=membership_status,
        ),
    )
    db.commit()
    return org, user, membership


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


def _valid_ticket_payload() -> dict[str, str]:
    return {
        "title": "SSO callback returns 502 on production tenant",
        "description": "Users attempting OIDC login receive 502 Bad Gateway after callback.",
        "product_service": "Identity Gateway",
        "category": "integration",
        "impact": "high",
    }


def test_customer_user_and_admin_can_create_tickets_and_record_event(
    client: TestClient,
    db_session: Session,
    ticket_settings: Settings,
) -> None:
    org, user, _ = _create_customer_with_org(
        db_session,
        ticket_settings,
        email="alice@acme.test",
        org_name="Acme Corp",
        org_slug="acme-corp",
        role_key=RoleKey.CUSTOMER_USER,
    )
    admin = create_user(
        db_session,
        UserCreateInput(
            email="admin@acme.test",
            display_name="Acme Admin",
            account_type=AccountType.CUSTOMER,
            status=AccountStatus.ACTIVE,
        ),
    )
    set_user_password(
        db_session,
        user=admin,
        plain_password="StrongPassword!123",
        settings=ticket_settings,
    )
    create_organization_membership(
        db_session,
        MembershipCreateInput(
            organization_id=org.id,
            user_id=admin.id,
            role_key=RoleKey.CUSTOMER_ADMIN,
            status=MembershipStatus.ACTIVE,
        ),
    )
    db_session.commit()

    login_data, csrf = _login_and_get_csrf(client, user.email)
    assert len(login_data["organizations"]) == 1
    assert login_data["organizations"][0]["id"] == str(org.id)

    create_resp = client.post(
        f"/api/v1/organizations/{org.id}/tickets",
        json=_valid_ticket_payload(),
        headers={"X-CSRF-Token": csrf},
    )
    assert create_resp.status_code == 201
    body = create_resp.json()
    assert body["organization_id"] == str(org.id)
    assert body["reference"].startswith("NT-")
    assert body["status"] == "new"
    assert body["assigned_engineer_display_name"] is None
    assert "created_by_user_id" not in body
    assert "assigned_engineer_user_id" not in body

    event_row = db_session.scalar(
        select(CustomerTicketEvent).where(CustomerTicketEvent.ticket_id == uuid.UUID(body["id"]))
    )
    assert event_row is not None
    assert event_row.event_type == CustomerTicketEventType.TICKET_CREATED.value

    _, admin_csrf = _login_and_get_csrf(client, admin.email)
    admin_create = client.post(
        f"/api/v1/organizations/{org.id}/tickets",
        json=_valid_ticket_payload(),
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert admin_create.status_code == 201


def test_create_ticket_rejects_client_controlled_fields_and_requires_csrf_and_auth(
    client: TestClient,
    db_session: Session,
    ticket_settings: Settings,
) -> None:
    org, user, _ = _create_customer_with_org(
        db_session,
        ticket_settings,
        email="bob@acme.test",
        org_name="Acme Beta",
        org_slug="acme-beta",
    )

    # Unauthenticated requests fail with 401
    unauth_post = client.post(
        f"/api/v1/organizations/{org.id}/tickets",
        json=_valid_ticket_payload(),
    )
    assert unauth_post.status_code == 401
    assert client.get(f"/api/v1/organizations/{org.id}/tickets").status_code == 401

    _, csrf = _login_and_get_csrf(client, user.email)

    # Missing or invalid CSRF fails with 403
    no_csrf = client.post(
        f"/api/v1/organizations/{org.id}/tickets",
        json=_valid_ticket_payload(),
    )
    assert no_csrf.status_code == 403

    bad_csrf = client.post(
        f"/api/v1/organizations/{org.id}/tickets",
        json=_valid_ticket_payload(),
        headers={"X-CSRF-Token": "invalid-token"},
    )
    assert bad_csrf.status_code == 403

    # Extra fields (organization_id, status, created_by_user_id, assigned_engineer_user_id) -> 422
    for forbidden_field, value in [
        ("organization_id", str(uuid.uuid4())),
        ("status", "resolved"),
        ("created_by_user_id", str(uuid.uuid4())),
        ("assigned_engineer_user_id", str(uuid.uuid4())),
    ]:
        payload = _valid_ticket_payload()
        payload[forbidden_field] = value
        resp = client.post(
            f"/api/v1/organizations/{org.id}/tickets",
            json=payload,
            headers={"X-CSRF-Token": csrf},
        )
        assert resp.status_code == 422


def test_create_ticket_validation_errors(
    client: TestClient,
    db_session: Session,
    ticket_settings: Settings,
) -> None:
    org, user, _ = _create_customer_with_org(
        db_session,
        ticket_settings,
        email="val@acme.test",
        org_name="Val Org",
        org_slug="val-org",
    )
    _, csrf = _login_and_get_csrf(client, user.email)

    invalid_cases = [
        {
            "title": "   ",
            "description": "Valid description text",
            "product_service": "API",
            "category": "bug",
            "impact": "low",
        },
        {
            "title": "Valid Title",
            "description": "short",
            "product_service": "API",
            "category": "bug",
            "impact": "low",
        },
        {
            "title": "Valid Title",
            "description": "Valid description text",
            "product_service": "API",
            "category": "unknown",
            "impact": "low",
        },
        {
            "title": "Valid Title",
            "description": "Valid description text",
            "product_service": "API",
            "category": "bug",
            "impact": "sev0",
        },
    ]
    for payload in invalid_cases:
        resp = client.post(
            f"/api/v1/organizations/{org.id}/tickets",
            json=payload,
            headers={"X-CSRF-Token": csrf},
        )
        assert resp.status_code == 422


def test_cross_tenant_isolation_and_404_for_foreign_or_missing_tickets(
    client: TestClient,
    db_session: Session,
    ticket_settings: Settings,
) -> None:
    org_a, user_a, _ = _create_customer_with_org(
        db_session,
        ticket_settings,
        email="usera@orga.test",
        org_name="Org A",
        org_slug="org-a",
    )
    org_b, user_b, _ = _create_customer_with_org(
        db_session,
        ticket_settings,
        email="userb@orgb.test",
        org_name="Org B",
        org_slug="org-b",
    )

    _, csrf_b = _login_and_get_csrf(client, user_b.email)
    b_ticket = client.post(
        f"/api/v1/organizations/{org_b.id}/tickets",
        json=_valid_ticket_payload(),
        headers={"X-CSRF-Token": csrf_b},
    ).json()

    _, csrf_a = _login_and_get_csrf(client, user_a.email)
    # User A cannot access Org B routes
    assert client.get(f"/api/v1/organizations/{org_b.id}/tickets").status_code == 403
    assert (
        client.post(
            f"/api/v1/organizations/{org_b.id}/tickets",
            json=_valid_ticket_payload(),
            headers={"X-CSRF-Token": csrf_a},
        ).status_code
        == 403
    )
    # User A requesting Org B ticket under Org A path receives 404
    assert (
        client.get(f"/api/v1/organizations/{org_a.id}/tickets/{b_ticket['id']}").status_code
        == 404
    )
    # Unknown ticket UUID receives 404
    assert (
        client.get(f"/api/v1/organizations/{org_a.id}/tickets/{uuid.uuid4()}").status_code
        == 404
    )


def test_suspended_membership_and_suspended_org_are_denied(
    client: TestClient,
    db_session: Session,
    ticket_settings: Settings,
) -> None:
    org_susp_mem, user_susp_mem, _ = _create_customer_with_org(
        db_session,
        ticket_settings,
        email="suspmem@acme.test",
        org_name="Susp Mem Org",
        org_slug="susp-mem-org",
        membership_status=MembershipStatus.SUSPENDED,
    )
    org_susp, user_susp_org, _ = _create_customer_with_org(
        db_session,
        ticket_settings,
        email="susporg@acme.test",
        org_name="Susp Org",
        org_slug="susp-org",
        org_status=OrganizationStatus.SUSPENDED,
    )

    login_m, csrf_m = _login_and_get_csrf(client, user_susp_mem.email)
    assert login_m["organizations"] == []
    assert client.get(f"/api/v1/organizations/{org_susp_mem.id}/tickets").status_code == 403
    assert (
        client.post(
            f"/api/v1/organizations/{org_susp_mem.id}/tickets",
            json=_valid_ticket_payload(),
            headers={"X-CSRF-Token": csrf_m},
        ).status_code
        == 403
    )

    login_o, _ = _login_and_get_csrf(client, user_susp_org.email)
    assert login_o["organizations"] == []
    assert client.get(f"/api/v1/organizations/{org_susp.id}/tickets").status_code == 403


def test_internal_user_support_grant_boundaries(
    client: TestClient,
    db_session: Session,
    ticket_settings: Settings,
) -> None:
    org, customer, _ = _create_customer_with_org(
        db_session,
        ticket_settings,
        email="cust@grant.test",
        org_name="Grant Org",
        org_slug="grant-org",
    )
    pse = _create_internal_user(
        db_session,
        ticket_settings,
        email="pse@nexttrace.test",
        display_name="Priya PSE",
        role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )
    manager = _create_internal_user(
        db_session,
        ticket_settings,
        email="mgr@nexttrace.test",
        display_name="Marcus Manager",
        role_key=RoleKey.SUPPORT_MANAGER,
    )

    # Customer creates a ticket
    _, cust_csrf = _login_and_get_csrf(client, customer.email)
    created = client.post(
        f"/api/v1/organizations/{org.id}/tickets",
        json=_valid_ticket_payload(),
        headers={"X-CSRF-Token": cust_csrf},
    ).json()

    # Internal PSE without grant -> 403, /auth/me has empty organizations
    login_pse, pse_csrf = _login_and_get_csrf(client, pse.email)
    assert login_pse["organizations"] == []
    assert client.get(f"/api/v1/organizations/{org.id}/tickets").status_code == 403

    # Grant active support access
    grant = grant_internal_support_access(
        db_session,
        organization_id=org.id,
        target_user_id=pse.id,
        granted_by_user_id=manager.id,
        reason="Investigating 502 callback",
        expires_at=utc_now() + timedelta(hours=2),
    )
    db_session.commit()

    # PSE can now read ticket list and detail, but cannot create customer ticket
    list_resp = client.get(f"/api/v1/organizations/{org.id}/tickets")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    detail_resp = client.get(f"/api/v1/organizations/{org.id}/tickets/{created['id']}")
    assert detail_resp.status_code == 200

    post_resp = client.post(
        f"/api/v1/organizations/{org.id}/tickets",
        json=_valid_ticket_payload(),
        headers={"X-CSRF-Token": pse_csrf},
    )
    assert post_resp.status_code == 403

    # Revoke grant -> 403
    revoke_internal_support_access(
        db_session,
        grant_id=grant.id,
        revoked_by_user_id=manager.id,
    )
    db_session.commit()
    assert client.get(f"/api/v1/organizations/{org.id}/tickets").status_code == 403

    # Expired grant -> 403
    expired_grant = grant_internal_support_access(
        db_session,
        organization_id=org.id,
        target_user_id=pse.id,
        granted_by_user_id=manager.id,
        reason="Expired check",
        expires_at=utc_now() + timedelta(hours=1),
    )
    expired_grant.expires_at = utc_now() - timedelta(minutes=5)
    db_session.commit()
    assert client.get(f"/api/v1/organizations/{org.id}/tickets").status_code == 403


def test_list_pagination_ordering_filtering_and_assigned_engineer_visibility(
    client: TestClient,
    db_session: Session,
    ticket_settings: Settings,
) -> None:
    org, customer, _ = _create_customer_with_org(
        db_session,
        ticket_settings,
        email="list@acme.test",
        org_name="List Org",
        org_slug="list-org",
    )
    active_pse = _create_internal_user(
        db_session,
        ticket_settings,
        email="active.pse@nexttrace.test",
        display_name="Active Engineer",
        role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )
    inactive_pse = _create_internal_user(
        db_session,
        ticket_settings,
        email="inactive.pse@nexttrace.test",
        display_name="Inactive Engineer",
        role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
        status=AccountStatus.DISABLED,
    )

    _, csrf = _login_and_get_csrf(client, customer.email)
    created_ids: list[str] = []
    for idx in range(3):
        payload = _valid_ticket_payload()
        payload["title"] = f"Ticket number {idx + 1}"
        resp = client.post(
            f"/api/v1/organizations/{org.id}/tickets",
            json=payload,
            headers={"X-CSRF-Token": csrf},
        )
        assert resp.status_code == 201
        created_ids.append(resp.json()["id"])

    # Assign active PSE to ticket 1, inactive PSE to ticket 2, and mark ticket 2 resolved
    t1 = db_session.scalar(select(Ticket).where(Ticket.id == uuid.UUID(created_ids[0])))
    t2 = db_session.scalar(select(Ticket).where(Ticket.id == uuid.UUID(created_ids[1])))
    assert t1 is not None and t2 is not None
    t1.assigned_engineer_user_id = active_pse.id
    t2.assigned_engineer_user_id = inactive_pse.id
    t2.status = TicketStatus.RESOLVED.value
    db_session.commit()

    # Pagination
    page1 = client.get(f"/api/v1/organizations/{org.id}/tickets?limit=2&offset=0").json()
    page2 = client.get(f"/api/v1/organizations/{org.id}/tickets?limit=2&offset=2").json()
    assert page1["total"] == 3
    assert len(page1["items"]) == 2
    assert len(page2["items"]) == 1
    assert {item["id"] for item in page1["items"] + page2["items"]} == set(created_ids)

    # Status filter
    resolved = client.get(f"/api/v1/organizations/{org.id}/tickets?status=resolved").json()
    assert resolved["total"] == 1
    assert resolved["items"][0]["id"] == created_ids[1]
    assert client.get(f"/api/v1/organizations/{org.id}/tickets?status=bogus").status_code == 422

    # Assigned engineer display name rules
    d1 = client.get(f"/api/v1/organizations/{org.id}/tickets/{created_ids[0]}").json()
    d2 = client.get(f"/api/v1/organizations/{org.id}/tickets/{created_ids[1]}").json()
    assert d1["assigned_engineer_display_name"] == "Active Engineer"
    assert d2["assigned_engineer_display_name"] is None
    assert "active.pse@nexttrace.test" not in str(d1)

    # /auth/me includes active customer orgs
    me_resp = client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["organizations"][0]["slug"] == "list-org"


def test_ticket_repository_requires_valid_tenant_context(
    db_session: Session,
    ticket_settings: Settings,
) -> None:
    org, user, _ = _create_customer_with_org(
        db_session,
        ticket_settings,
        email="repo@acme.test",
        org_name="Repo Org",
        org_slug="repo-org",
    )
    repo = TicketRepository(db_session)
    ctx = TenantContext(
        organization_id=org.id,
        actor_user_id=user.id,
        actor_account_type=AccountType.CUSTOMER,
        access_kind=TenantAccessKind.CUSTOMER_MEMBERSHIP,
        effective_role_key=RoleKey.CUSTOMER_USER,
        permissions=frozenset({"customer.tickets.create", "customer.tickets.read"}),
    )
    created = repo.create(
        ctx,
        reference="NT-TEST000001",
        title="Repository test ticket",
        description="Testing repository tenant scoping.",
        product_service="Core API",
        category=TicketCategory.BUG,
        impact=TicketImpact.MEDIUM,
        created_by_user_id=user.id,
    )
    assert created.organization_id == org.id

    with pytest.raises(DomainValidationError):
        repo.list_for_tenant(None)  # type: ignore[arg-type]
