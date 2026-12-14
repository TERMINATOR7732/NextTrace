"""Security, enrollment, authentication, and protocol tests for M06 Diagnostic Agent."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import timedelta

import app.models  # noqa: F401
import pytest
from app.api.dependencies import get_app_settings, get_db
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.main import create_app
from app.models.agent import (
    AgentEnrollmentCode,
    DiagnosticAgentDevice,
    DiagnosticAgentJob,
)
from app.models.auth import AuthAuditEvent
from app.models.enums import (
    AccountStatus,
    AccountType,
    AgentDeviceStatus,
    AgentJobStatus,
    AuthEventType,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
    TicketCategory,
    TicketImpact,
    TicketPriority,
    TicketStatus,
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
from app.services.support_access import grant_internal_support_access
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def agent_settings() -> Settings:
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
def agent_engine() -> Generator[Engine, None, None]:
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
def session_factory(agent_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=agent_engine,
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
    agent_settings: Settings,
) -> Generator[TestClient, None, None]:
    get_settings.cache_clear()
    app = create_app(settings_override=agent_settings)

    def _override_db() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: agent_settings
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
            role_key=RoleKey.CUSTOMER_ADMIN,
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
    role_key: RoleKey = RoleKey.PRODUCT_SUPPORT_ENGINEER,
):
    user = create_user(
        db,
        UserCreateInput(
            email=email,
            display_name="Internal Engineer",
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


def _login(client: TestClient, email: str) -> str:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword!123"},
    )
    assert resp.status_code == 200
    csrf_resp = client.get("/api/v1/auth/csrf")
    assert csrf_resp.status_code == 200
    return str(csrf_resp.json()["csrf_token"])


def test_internal_user_enrollment_code_lifecycle_and_hashing(
    client: TestClient,
    db_session: Session,
    agent_settings: Settings,
) -> None:
    _create_internal_user(db_session, agent_settings, email="pse.agent@nexttrace.test")
    csrf = _login(client, "pse.agent@nexttrace.test")

    # CSRF required
    no_csrf = client.post(
        "/api/v1/internal/agents/enrollment-codes",
        json={"device_name_hint": "PSE-WORKSTATION", "expires_in_minutes": 15},
    )
    assert no_csrf.status_code == 403

    create_resp = client.post(
        "/api/v1/internal/agents/enrollment-codes",
        headers={"X-CSRF-Token": csrf},
        json={"device_name_hint": "PSE-WORKSTATION", "expires_in_minutes": 15},
    )
    assert create_resp.status_code == 201
    data = create_resp.json()
    assert data["enrollment_code"].startswith("NT-AG-")
    assert data["device_name_hint"] == "PSE-WORKSTATION"

    # Stored hashed only
    stored_code = db_session.scalar(
        select(AgentEnrollmentCode).where(AgentEnrollmentCode.id == uuid.UUID(data["code_id"]))
    )
    assert stored_code is not None
    assert stored_code.code_hash != data["enrollment_code"]
    assert data["enrollment_code"] not in stored_code.code_hash

    audit_created = db_session.scalar(
        select(AuthAuditEvent).where(
            AuthAuditEvent.event_type == AuthEventType.AGENT_ENROLLMENT_CODE_CREATED
        )
    )
    assert audit_created is not None


def test_customer_cannot_manage_or_enroll_agents(
    client: TestClient,
    db_session: Session,
    agent_settings: Settings,
) -> None:
    _create_customer_with_org(
        db_session,
        agent_settings,
        email="cust.admin@acme.test",
        org_name="Acme Corp",
        org_slug="acme-corp",
    )
    csrf = _login(client, "cust.admin@acme.test")

    for method, path in (
        ("POST", "/api/v1/internal/agents/enrollment-codes"),
        ("GET", "/api/v1/internal/agents/enrollment-codes"),
        ("POST", f"/api/v1/internal/agents/enrollment-codes/{uuid.uuid4()}/revoke"),
        ("GET", "/api/v1/internal/agents/installer/metadata"),
        ("GET", "/api/v1/internal/agents/installer/download"),
        ("GET", "/api/v1/internal/agents"),
        ("GET", f"/api/v1/internal/agents/{uuid.uuid4()}"),
        ("POST", f"/api/v1/internal/agents/{uuid.uuid4()}/revoke"),
    ):
        resp = client.request(method, path, headers={"X-CSRF-Token": csrf}, json={})
        assert resp.status_code == 403

    unauth_rotate = client.post("/api/v1/agent/rotate-credential")
    assert unauth_rotate.status_code == 401


def test_enrollment_exchange_token_hashing_reuse_expiry_and_invalid(
    client: TestClient,
    db_session: Session,
    agent_settings: Settings,
) -> None:
    _create_internal_user(db_session, agent_settings, email="pse.enroll@nexttrace.test")
    csrf = _login(client, "pse.enroll@nexttrace.test")

    code_resp = client.post(
        "/api/v1/internal/agents/enrollment-codes",
        headers={"X-CSRF-Token": csrf},
        json={"device_name_hint": "WIN11-PSE", "expires_in_minutes": 15},
    )
    assert code_resp.status_code == 201
    enrollment_code = code_resp.json()["enrollment_code"]

    # Invalid code fails
    bad_resp = client.post(
        "/api/v1/agent/enroll",
        json={
            "enrollment_code": "NT-AG-invalid_code_value",
            "device_name": "WIN11-PSE",
            "os_family": "Windows",
            "os_version": "11",
            "agent_version": "0.6.0",
            "capabilities": ["agent.health", "agent.version"],
        },
    )
    assert bad_resp.status_code == 400

    # Valid enrollment succeeds
    enroll_resp = client.post(
        "/api/v1/agent/enroll",
        json={
            "enrollment_code": enrollment_code,
            "device_name": "WIN11-PSE",
            "os_family": "Windows",
            "os_version": "11",
            "agent_version": "0.6.0",
            "capabilities": ["agent.health", "agent.version", "agent.platform_info"],
        },
    )
    assert enroll_resp.status_code == 201
    enrolled = enroll_resp.json()
    assert enrolled["device_token"].startswith("ntd_")
    assert enrolled["device_name"] == "WIN11-PSE"

    device_row = db_session.scalar(
        select(DiagnosticAgentDevice).where(
            DiagnosticAgentDevice.id == uuid.UUID(enrolled["device_id"])
        )
    )
    assert device_row is not None
    assert device_row.credential_hash != enrolled["device_token"]
    assert enrolled["device_token"] not in device_row.credential_hash

    # Reusing used enrollment code fails
    reuse_resp = client.post(
        "/api/v1/agent/enroll",
        json={
            "enrollment_code": enrollment_code,
            "device_name": "WIN11-PSE-2",
            "os_family": "Windows",
            "os_version": "11",
            "agent_version": "0.6.0",
            "capabilities": ["agent.health"],
        },
    )
    assert reuse_resp.status_code == 400

    # Expired enrollment code fails
    exp_resp = client.post(
        "/api/v1/internal/agents/enrollment-codes",
        headers={"X-CSRF-Token": csrf},
        json={"expires_in_minutes": 5},
    )
    assert exp_resp.status_code == 201
    exp_data = exp_resp.json()
    exp_row = db_session.scalar(
        select(AgentEnrollmentCode).where(AgentEnrollmentCode.id == uuid.UUID(exp_data["code_id"]))
    )
    assert exp_row is not None
    exp_row.expires_at = utc_now() - timedelta(minutes=1)
    db_session.commit()

    expired_enroll = client.post(
        "/api/v1/agent/enroll",
        json={
            "enrollment_code": exp_data["enrollment_code"],
            "device_name": "EXPIRED-BOX",
            "os_family": "Windows",
            "os_version": "11",
            "agent_version": "0.6.0",
            "capabilities": ["agent.health"],
        },
    )
    assert expired_enroll.status_code == 400


def test_agent_auth_isolation_heartbeat_job_polling_and_revocation(
    client: TestClient,
    db_session: Session,
    agent_settings: Settings,
) -> None:
    org, cust_user = _create_customer_with_org(
        db_session,
        agent_settings,
        email="cust.owner@beta.test",
        org_name="Beta Org",
        org_slug="beta-org",
    )
    internal_user = _create_internal_user(
        db_session,
        agent_settings,
        email="pse.ops@nexttrace.test",
    )
    admin_user = _create_internal_user(
        db_session,
        agent_settings,
        email="admin.ops@nexttrace.test",
        role_key=RoleKey.PLATFORM_ADMIN,
    )
    ticket = Ticket(
        organization_id=org.id,
        created_by_user_id=cust_user.id,
        reference="NT-9001",
        title="Agent protocol verification ticket",
        description="Used for M06 protocol envelope test.",
        product_service="NextTrace Core",
        category=TicketCategory.BUG.value,
        impact=TicketImpact.LOW.value,
        status=TicketStatus.OPEN.value,
        priority=TicketPriority.NORMAL.value,
    )
    db_session.add(ticket)
    grant_internal_support_access(
        db_session,
        organization_id=org.id,
        target_user_id=internal_user.id,
        granted_by_user_id=admin_user.id,
        reason="M06 diagnostic agent verification grant",
        expires_at=utc_now() + timedelta(hours=4),
    )
    db_session.commit()
    csrf = _login(client, "pse.ops@nexttrace.test")

    code_resp = client.post(
        "/api/v1/internal/agents/enrollment-codes",
        headers={"X-CSRF-Token": csrf},
        json={"device_name_hint": "OPS-BOX"},
    )
    assert code_resp.status_code == 201
    enroll_resp = client.post(
        "/api/v1/agent/enroll",
        json={
            "enrollment_code": code_resp.json()["enrollment_code"],
            "device_name": "OPS-BOX",
            "os_family": "Windows",
            "os_version": "11",
            "agent_version": "0.6.0",
            "capabilities": ["agent.health", "agent.version"],
        },
    )
    assert enroll_resp.status_code == 201
    device_id = enroll_resp.json()["device_id"]
    device_token = enroll_resp.json()["device_token"]

    # Browser session cookies are rejected on agent endpoints
    cookie_heartbeat = client.post(
        "/api/v1/agent/heartbeat",
        json={
            "agent_version": "0.6.0",
            "os_family": "Windows",
            "os_version": "11",
            "health_status": "healthy",
            "capabilities": ["agent.health"],
        },
    )
    assert cookie_heartbeat.status_code == 401
    cookie_jobs = client.get("/api/v1/agent/jobs/next")
    assert cookie_jobs.status_code == 401

    # Agent Bearer token is rejected on user/internal routes
    agent_headers = {"Authorization": f"Bearer {device_token}"}
    with TestClient(client.app) as bare_client:
        assert bare_client.get("/api/v1/auth/me", headers=agent_headers).status_code == 401
        assert bare_client.get("/api/v1/internal/agents", headers=agent_headers).status_code == 401
        assert bare_client.get("/api/v1/internal/tickets", headers=agent_headers).status_code == 401

    # Disallowed capability rejected at heartbeat
    bad_cap_hb = client.post(
        "/api/v1/agent/heartbeat",
        headers=agent_headers,
        json={
            "agent_version": "0.6.0",
            "os_family": "Windows",
            "os_version": "11",
            "health_status": "healthy",
            "capabilities": ["shell.exec"],
        },
    )
    assert bad_cap_hb.status_code == 422

    # Valid heartbeat succeeds and updates metadata
    hb_resp = client.post(
        "/api/v1/agent/heartbeat",
        headers=agent_headers,
        json={
            "agent_version": "0.6.1",
            "os_family": "Windows",
            "os_version": "11",
            "health_status": "healthy",
            "capabilities": ["agent.health", "agent.version", "agent.platform_info"],
        },
    )
    assert hb_resp.status_code == 200
    assert hb_resp.json()["device_id"] == device_id
    assert hb_resp.json()["status"] == "active"

    # No jobs -> safe null envelope
    empty_jobs = client.get("/api/v1/agent/jobs/next", headers=agent_headers)
    assert empty_jobs.status_code == 200
    assert empty_jobs.json() == {"protocol_version": "1.0", "job": None}

    # Seed an expired job, a disallowed capability job, and one valid job
    db_session.add_all(
        [
            DiagnosticAgentJob(
                organization_id=org.id,
                ticket_id=ticket.id,
                device_id=uuid.UUID(device_id),
                issued_by_user_id=internal_user.id,
                capability_id="agent.health",
                status=AgentJobStatus.PENDING.value,
                correlation_id="corr-expired",
                nonce="nonce-expired-1",
                expires_at=utc_now() - timedelta(minutes=5),
            ),
            DiagnosticAgentJob(
                organization_id=org.id,
                ticket_id=ticket.id,
                device_id=uuid.UUID(device_id),
                issued_by_user_id=internal_user.id,
                capability_id="shell.exec",
                status=AgentJobStatus.PENDING.value,
                correlation_id="corr-disallowed",
                nonce="nonce-disallowed-2",
                expires_at=utc_now() + timedelta(minutes=10),
            ),
            DiagnosticAgentJob(
                organization_id=org.id,
                ticket_id=ticket.id,
                device_id=uuid.UUID(device_id),
                issued_by_user_id=internal_user.id,
                capability_id="agent.version",
                status=AgentJobStatus.PENDING.value,
                correlation_id="corr-valid",
                nonce="nonce-valid-3",
                expires_at=utc_now() + timedelta(minutes=10),
            ),
        ]
    )
    db_session.commit()

    next_job = client.get("/api/v1/agent/jobs/next", headers=agent_headers)
    assert next_job.status_code == 200
    job_payload = next_job.json()
    assert job_payload["protocol_version"] == "1.0"
    assert job_payload["job"] is not None
    assert job_payload["job"]["capability_id"] == "agent.version"
    assert job_payload["job"]["status"] == "delivered"

    # Internal listing & detail never leak credential_hash or device_token
    list_resp = client.get("/api/v1/internal/agents")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
    assert "credential_hash" not in list_resp.text
    assert device_token not in list_resp.text

    detail_resp = client.get(f"/api/v1/internal/agents/{device_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["agent_version"] == "0.6.1"
    assert "credential_hash" not in detail_resp.text

    # Revoke device -> writes audit event and immediately rejects token
    revoke_resp = client.post(
        f"/api/v1/internal/agents/{device_id}/revoke",
        headers={"X-CSRF-Token": csrf},
    )
    assert revoke_resp.status_code == 200
    assert revoke_resp.json()["status"] == AgentDeviceStatus.REVOKED.value

    revoked_hb = client.post(
        "/api/v1/agent/heartbeat",
        headers=agent_headers,
        json={
            "agent_version": "0.6.1",
            "os_family": "Windows",
            "os_version": "11",
            "health_status": "healthy",
            "capabilities": ["agent.health"],
        },
    )
    assert revoked_hb.status_code == 401
    assert client.get("/api/v1/agent/jobs/next", headers=agent_headers).status_code == 401

    revoke_audit = db_session.scalar(
        select(AuthAuditEvent).where(AuthAuditEvent.event_type == AuthEventType.AGENT_REVOKED)
    )
    assert revoke_audit is not None
    auth_fail_audit = db_session.scalar(
        select(AuthAuditEvent).where(AuthAuditEvent.event_type == AuthEventType.AGENT_AUTH_FAILED)
    )
    assert auth_fail_audit is not None


def test_m17_enrollment_code_listing_revocation_audit_and_rotation(
    client: TestClient,
    db_session: Session,
    agent_settings: Settings,
) -> None:
    _create_internal_user(db_session, agent_settings, email="pse.m17@nexttrace.test")
    _create_internal_user(db_session, agent_settings, email="other.pse@nexttrace.test")
    csrf = _login(client, "pse.m17@nexttrace.test")

    code_pending = client.post(
        "/api/v1/internal/agents/enrollment-codes",
        headers={"X-CSRF-Token": csrf},
        json={"device_name_hint": "PSE-M17-WIN11", "expires_in_minutes": 15},
    )
    assert code_pending.status_code == 201
    pending_data = code_pending.json()

    code_to_revoke = client.post(
        "/api/v1/internal/agents/enrollment-codes",
        headers={"X-CSRF-Token": csrf},
        json={"device_name_hint": "STALE-BOX", "expires_in_minutes": 15},
    )
    assert code_to_revoke.status_code == 201
    revoke_target = code_to_revoke.json()

    list_before = client.get("/api/v1/internal/agents/enrollment-codes")
    assert list_before.status_code == 200
    items = list_before.json()
    assert len(items) == 2
    assert all(item["status"] == "pending" for item in items)
    assert pending_data["enrollment_code"] not in list_before.text
    assert "code_hash" not in list_before.text

    revoke_code_resp = client.post(
        f"/api/v1/internal/agents/enrollment-codes/{revoke_target['code_id']}/revoke",
        headers={"X-CSRF-Token": csrf},
    )
    assert revoke_code_resp.status_code == 200
    assert revoke_code_resp.json()["status"] == "revoked"

    revoked_enroll = client.post(
        "/api/v1/agent/enroll",
        json={
            "enrollment_code": revoke_target["enrollment_code"],
            "device_name": "STALE-BOX",
            "os_family": "Windows",
            "os_version": "11",
            "agent_version": "0.7.0",
            "capabilities": ["agent.health"],
        },
    )
    assert revoked_enroll.status_code == 400
    assert "revoked" in revoked_enroll.json()["error"]["message"].lower()

    fail_audit = db_session.scalar(
        select(AuthAuditEvent).where(
            AuthAuditEvent.event_type == AuthEventType.AGENT_ENROLLMENT_FAILED
        )
    )
    assert fail_audit is not None

    enroll_resp = client.post(
        "/api/v1/agent/enroll",
        json={
            "enrollment_code": pending_data["enrollment_code"],
            "device_name": "PSE-M17-WIN11",
            "os_family": "Windows",
            "os_version": "11",
            "agent_version": "0.7.0",
            "capabilities": ["agent.health", "agent.version"],
        },
    )
    assert enroll_resp.status_code == 201
    enrolled = enroll_resp.json()
    old_token = enrolled["device_token"]

    # Used code cannot be revoked
    conflict_revoke = client.post(
        f"/api/v1/internal/agents/enrollment-codes/{pending_data['code_id']}/revoke",
        headers={"X-CSRF-Token": csrf},
    )
    assert conflict_revoke.status_code == 409

    # Rotate credential -> new token works, old token fails immediately
    rotate_resp = client.post(
        "/api/v1/agent/rotate-credential",
        headers={"Authorization": f"Bearer {old_token}"},
    )
    assert rotate_resp.status_code == 200
    rotated = rotate_resp.json()
    new_token = rotated["device_token"]
    assert new_token.startswith("ntd_")
    assert new_token != old_token

    assert (
        client.post(
            "/api/v1/agent/heartbeat",
            headers={"Authorization": f"Bearer {old_token}"},
            json={
                "agent_version": "0.7.0",
                "os_family": "Windows",
                "os_version": "11",
                "health_status": "healthy",
                "capabilities": ["agent.health"],
            },
        ).status_code
        == 401
    )

    ok_hb = client.post(
        "/api/v1/agent/heartbeat",
        headers={"Authorization": f"Bearer {new_token}"},
        json={
            "agent_version": "0.7.0",
            "os_family": "Windows",
            "os_version": "11",
            "health_status": "error",
            "capabilities": ["agent.health", "agent.version"],
        },
    )
    assert ok_hb.status_code == 200

    detail = client.get(f"/api/v1/internal/agents/{enrolled['device_id']}")
    assert detail.status_code == 200
    assert detail.json()["health_status"] == "error"
    assert detail.json()["credential_rotated_at"] is not None


def test_m17_enrollment_rate_limit_and_installer_verification(
    tmp_path,
    session_factory: sessionmaker[Session],
    db_session: Session,
) -> None:
    import hashlib

    installer_file = tmp_path / "NextTraceAgent-Setup-0.7.0.exe"
    installer_bytes = b"MZ-synthetic-test-installer-payload"
    installer_file.write_bytes(installer_bytes)
    actual_sha256 = hashlib.sha256(installer_bytes).hexdigest()

    settings_limited = Settings(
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
        rate_limit_enabled=True,
        rate_limit_agent_enroll_requests=2,
        rate_limit_agent_enroll_window_seconds=60,
        agent_installer_path=str(installer_file),
        agent_installer_sha256=actual_sha256,
    )
    _create_internal_user(db_session, settings_limited, email="pse.inst@nexttrace.test")

    get_settings.cache_clear()
    app = create_app(settings_override=settings_limited)

    def _override_db() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: settings_limited

    with TestClient(app) as tc:
        _login(tc, "pse.inst@nexttrace.test")

        meta_resp = tc.get("/api/v1/internal/agents/installer/metadata")
        assert meta_resp.status_code == 200
        meta = meta_resp.json()
        assert meta["available"] is True
        assert meta["filename"] == "NextTraceAgent-Setup-0.7.0.exe"
        assert meta["version"] == "0.7.0"
        assert meta["sha256"] == actual_sha256
        assert meta["signed"] is False
        assert str(tmp_path) not in meta_resp.text

        dl_resp = tc.get("/api/v1/internal/agents/installer/download")
        assert dl_resp.status_code == 200
        assert dl_resp.content == installer_bytes
        assert dl_resp.headers.get("x-content-type-options") == "nosniff"
        assert "attachment" in (dl_resp.headers.get("content-disposition") or "")

        # Bad checksum fails closed
        settings_bad_hash = settings_limited.model_copy(
            update={"agent_installer_sha256": "0" * 64}
        )
        app.dependency_overrides[get_app_settings] = lambda: settings_bad_hash
        bad_meta = tc.get("/api/v1/internal/agents/installer/metadata")
        assert bad_meta.status_code == 200
        assert bad_meta.json()["available"] is False
        assert tc.get("/api/v1/internal/agents/installer/download").status_code == 404
        app.dependency_overrides[get_app_settings] = lambda: settings_limited

        # Enroll rate limit triggers HTTP 429 on 3rd attempt
        for _ in range(2):
            resp = tc.post(
                "/api/v1/agent/enroll",
                json={
                    "enrollment_code": "NT-AG-invalid_rate_test",
                    "device_name": "WIN11-RL",
                    "os_family": "Windows",
                    "os_version": "11",
                    "agent_version": "0.7.0",
                    "capabilities": ["agent.health"],
                },
            )
            assert resp.status_code == 400
        throttled = tc.post(
            "/api/v1/agent/enroll",
            json={
                "enrollment_code": "NT-AG-invalid_rate_test",
                "device_name": "WIN11-RL",
                "os_family": "Windows",
                "os_version": "11",
                "agent_version": "0.7.0",
                "capabilities": ["agent.health"],
            },
        )
        assert throttled.status_code == 429
        assert "Retry-After" in throttled.headers
