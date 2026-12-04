"""Integration and security tests for M09 Incident, Problem, and PIR management."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta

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
from app.models.sla import TicketSlaInstance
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
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def m09_settings() -> Settings:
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
def m09_engine() -> Generator[Engine, None, None]:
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
def session_factory(m09_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=m09_engine,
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
    m09_settings: Settings,
) -> Generator[TestClient, None, None]:
    get_settings.cache_clear()
    app = create_app(settings_override=m09_settings)

    def _override_db() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: m09_settings
    with TestClient(app) as test_client:
        yield test_client


def _create_customer(db: Session, settings: Settings, *, email: str, slug: str):
    org = create_organization(
        db,
        OrganizationCreateInput(name=f"Org {slug}", slug=slug, status=OrganizationStatus.ACTIVE),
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


def _create_internal(
    db: Session,
    settings: Settings,
    *,
    email: str,
    role_key: RoleKey,
):
    user = create_user(
        db,
        UserCreateInput(
            email=email,
            display_name=email.split("@")[0],
            account_type=AccountType.INTERNAL,
            status=AccountStatus.ACTIVE,
        ),
    )
    set_user_password(db, user=user, plain_password="StrongPassword!123", settings=settings)
    assign_global_internal_role(db, GlobalRoleAssignmentInput(user_id=user.id, role_key=role_key))
    db.commit()
    return user


def _login_and_csrf(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword!123"},
    )
    assert resp.status_code == 200, resp.text
    csrf = client.get("/api/v1/auth/csrf")
    assert csrf.status_code == 200
    data = csrf.json()
    return {data["header_name"]: data["csrf_token"]}


def test_incident_lifecycle_shared_disclosure_sla_and_pir(
    db_session: Session,
    client: TestClient,
    m09_settings: Settings,
) -> None:
    org_a, cust_a = _create_customer(
        db_session, m09_settings, email="cust-a@example.com", slug="org-a"
    )
    org_b, _cust_b = _create_customer(
        db_session, m09_settings, email="cust-b@example.com", slug="org-b"
    )
    admin = _create_internal(
        db_session, m09_settings, email="admin@nexttrace.io", role_key=RoleKey.PLATFORM_ADMIN
    )
    manager = _create_internal(
        db_session, m09_settings, email="mgr@nexttrace.io", role_key=RoleKey.SUPPORT_MANAGER
    )
    pse = _create_internal(
        db_session,
        m09_settings,
        email="pse@nexttrace.io",
        role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )
    expires_at = datetime.now(UTC) + timedelta(hours=8)
    grant_internal_support_access(
        db_session,
        organization_id=org_a.id,
        target_user_id=manager.id,
        granted_by_user_id=admin.id,
        reason="Incident coordination",
        expires_at=expires_at,
    )
    grant_internal_support_access(
        db_session,
        organization_id=org_b.id,
        target_user_id=manager.id,
        granted_by_user_id=admin.id,
        reason="Incident coordination",
        expires_at=expires_at,
    )
    grant_internal_support_access(
        db_session,
        organization_id=org_a.id,
        target_user_id=pse.id,
        granted_by_user_id=admin.id,
        reason="Org A triage",
        expires_at=expires_at,
    )
    db_session.commit()

    # Create a ticket for Org A via customer endpoint and capture its SLA deadline
    cust_headers = _login_and_csrf(client, "cust-a@example.com")
    ticket_resp = client.post(
        f"/api/v1/organizations/{org_a.id}/tickets",
        headers=cust_headers,
        json={
            "title": "Gateway 502 errors",
            "description": "Repeated 502 responses on /v1/orders",
            "product_service": "api-gateway",
            "category": "bug",
            "impact": "high",
        },
    )
    assert ticket_resp.status_code == 201, ticket_resp.text
    ticket_a_id = ticket_resp.json()["id"]
    ticket_a_uuid = uuid.UUID(ticket_a_id)
    sla_before = db_session.scalar(
        select(TicketSlaInstance).where(TicketSlaInstance.ticket_id == ticket_a_uuid)
    )

    # Manager creates a shared incident affecting Org A and Org B
    mgr_headers = _login_and_csrf(client, "mgr@nexttrace.io")
    create_resp = client.post(
        "/api/v1/internal/incidents",
        headers=mgr_headers,
        json={
            "title": "EU Gateway 502 Outage",
            "description": "Upstream TLS handshake failures",
            "severity": "sev1",
            "affected_services": ["api-gateway"],
            "is_shared": True,
            "organization_ids": [str(org_a.id), str(org_b.id)],
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    inc = create_resp.json()
    inc_id = inc["id"]
    assert inc["severity"] == "sev1"
    assert inc["status"] == "detected"
    assert len(inc["organizations"]) == 2

    # Link Org A's ticket and verify SLA visibility
    link_resp = client.post(
        f"/api/v1/internal/incidents/{inc_id}/tickets",
        headers=mgr_headers,
        json={"ticket_id": ticket_a_id},
    )
    assert link_resp.status_code == 200, link_resp.text
    assert len(link_resp.json()["linked_tickets"]) == 1

    # Add internal note (must never leak to customers)
    note_resp = client.post(
        f"/api/v1/internal/incidents/{inc_id}/notes",
        headers=mgr_headers,
        json={"summary": "Internal root hypothesis", "body": "SECRET_INTERNAL_STACK_TRACE"},
    )
    assert note_resp.status_code == 200

    # Publishing customer update without explicit confirmation fails
    unconfirmed = client.post(
        f"/api/v1/internal/incidents/{inc_id}/customer-updates",
        headers=mgr_headers,
        json={
            "organization_ids": [str(org_a.id), str(org_b.id)],
            "title": "Service Degradation Notice",
            "body": "We are mitigating elevated 502 errors.",
            "confirm_customer_visible": False,
        },
    )
    assert unconfirmed.status_code == 400

    # Publishing confirmed customer update succeeds
    published = client.post(
        f"/api/v1/internal/incidents/{inc_id}/customer-updates",
        headers=mgr_headers,
        json={
            "organization_ids": [str(org_a.id), str(org_b.id)],
            "title": "Service Degradation Notice",
            "body": "We are mitigating elevated 502 errors.",
            "confirm_customer_visible": True,
        },
    )
    assert published.status_code == 201

    # Resolve incident -> verify linked ticket is NOT auto-resolved & SLA unchanged
    res_resp = client.post(
        f"/api/v1/internal/incidents/{inc_id}/transition",
        headers=mgr_headers,
        json={"status": "resolved", "mitigation_summary": "Rolled back edge config"},
    )
    assert res_resp.status_code == 200
    assert res_resp.json()["status"] == "resolved"
    assert res_resp.json()["linked_tickets"][0]["status"] == "new"
    sla_after = db_session.scalar(
        select(TicketSlaInstance).where(TicketSlaInstance.ticket_id == ticket_a_uuid)
    )
    if sla_before and sla_after:
        assert sla_after.resolution_deadline_at == sla_before.resolution_deadline_at

    # Reopen without justification fails; with justification succeeds
    reopen_fail = client.post(
        f"/api/v1/internal/incidents/{inc_id}/transition",
        headers=mgr_headers,
        json={"status": "investigating"},
    )
    assert reopen_fail.status_code == 400
    reopen_ok = client.post(
        f"/api/v1/internal/incidents/{inc_id}/transition",
        headers=mgr_headers,
        json={"status": "investigating", "justification": "Error rate spiked again in EU-West"},
    )
    assert reopen_ok.status_code == 200
    assert reopen_ok.json()["status"] == "investigating"

    # PIR workflow: draft -> cannot publish directly -> submit -> approve -> publish
    pir_draft = client.put(
        f"/api/v1/internal/incidents/{inc_id}/postmortem",
        headers=mgr_headers,
        json={
            "summary": "Gateway TLS config regression caused 12m outage",
            "customer_service_impact": "20% of EU-West API calls failed with 502",
            "timeline_summary": "10:00 detected, 10:12 mitigated",
            "detection_method": "Synthetic edge probe",
            "root_cause": "Bad TLS cipher suite rollout",
        },
    )
    assert pir_draft.status_code == 200
    assert pir_draft.json()["status"] == "draft"

    pub_too_early = client.post(
        f"/api/v1/internal/incidents/{inc_id}/postmortem/publish",
        headers=mgr_headers,
    )
    assert pub_too_early.status_code == 400

    # PSE cannot publish customer updates or approve PIRs
    pse_headers = _login_and_csrf(client, "pse@nexttrace.io")
    pse_pub_deny = client.post(
        f"/api/v1/internal/incidents/{inc_id}/customer-updates",
        headers=pse_headers,
        json={
            "organization_ids": [str(org_a.id)],
            "title": "Unauthorized",
            "body": "Should fail",
            "confirm_customer_visible": True,
        },
    )
    assert pse_pub_deny.status_code == 403

    # PSE only sees Org A in the shared incident (zero Org B leakage)
    pse_view = client.get(f"/api/v1/internal/incidents/{inc_id}")
    assert pse_view.status_code == 200
    assert [o["organization_id"] for o in pse_view.json()["organizations"]] == [str(org_a.id)]

    # Manager submits, approves, and publishes PIR
    mgr_headers = _login_and_csrf(client, "mgr@nexttrace.io")
    assert (
        client.post(
            f"/api/v1/internal/incidents/{inc_id}/postmortem/submit", headers=mgr_headers
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/internal/incidents/{inc_id}/postmortem/review",
            headers=mgr_headers,
            json={"decision": "approved", "review_notes": "Verified timeline and actions"},
        ).status_code
        == 200
    )
    pub_pir = client.post(
        f"/api/v1/internal/incidents/{inc_id}/postmortem/publish", headers=mgr_headers
    )
    assert pub_pir.status_code == 200
    assert pub_pir.json()["status"] == "published"

    # Customer A logs in: sees ONLY Org A announcement, zero internal notes or Org B info
    _login_and_csrf(client, "cust-a@example.com")
    assert client.get("/api/v1/internal/incidents").status_code == 403
    assert client.get(f"/api/v1/organizations/{org_b.id}/incidents").status_code in {403, 404}

    cust_updates = client.get(f"/api/v1/organizations/{org_a.id}/incidents")
    assert cust_updates.status_code == 200
    payload_text = cust_updates.text
    assert "Service Degradation Notice" in payload_text
    assert "SECRET_INTERNAL_STACK_TRACE" not in payload_text
    assert str(org_b.id) not in payload_text
    assert "org-b" not in payload_text


def test_problem_root_cause_and_linking(
    db_session: Session,
    client: TestClient,
    m09_settings: Settings,
) -> None:
    _create_internal(
        db_session,
        m09_settings,
        email="pse-prob@nexttrace.io",
        role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )
    headers = _login_and_csrf(client, "pse-prob@nexttrace.io")

    inc = client.post(
        "/api/v1/internal/incidents",
        headers=headers,
        json={
            "title": "Connection pool exhaustion",
            "description": "DB pool saturated",
            "severity": "sev2",
        },
    ).json()

    prb_resp = client.post(
        "/api/v1/internal/problems",
        headers=headers,
        json={
            "title": "Leak in checkout DB pool",
            "description": "Connections not returned on timeout",
            "suspected_root_cause": "Missing finally close block",
        },
    )
    assert prb_resp.status_code == 201
    prb_id = prb_resp.json()["id"]

    # Cannot mark root_cause_identified without confirmed_root_cause
    bad_transition = client.post(
        f"/api/v1/internal/problems/{prb_id}/transition",
        headers=headers,
        json={"status": "root_cause_identified"},
    )
    assert bad_transition.status_code == 400

    # Confirm root cause, transition, and link incident
    patch_resp = client.patch(
        f"/api/v1/internal/problems/{prb_id}",
        headers=headers,
        json={
            "confirmed_root_cause": "Async cancellation skipped connection release in PoolClient",
            "workaround": "Restart worker pods every 6h",
        },
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["has_confirmed_root_cause"] is True

    ok_transition = client.post(
        f"/api/v1/internal/problems/{prb_id}/transition",
        headers=headers,
        json={"status": "root_cause_identified"},
    )
    assert ok_transition.status_code == 200
    assert ok_transition.json()["status"] == "root_cause_identified"

    link_inc = client.post(
        f"/api/v1/internal/problems/{prb_id}/incidents",
        headers=headers,
        json={"incident_id": inc["id"]},
    )
    assert link_inc.status_code == 200
    assert len(link_inc.json()["linked_incidents"]) == 1
