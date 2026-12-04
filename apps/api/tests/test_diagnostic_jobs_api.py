"""Comprehensive security and workflow tests for M07 Sandboxed Diagnostic Execution."""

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
from app.models.agent import DiagnosticAgentJob, OrganizationDiagnosticTargetPolicy
from app.models.auth import AuthAuditEvent
from app.models.enums import (
    AccountStatus,
    AccountType,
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
from app.models.ticket import InvestigationEvidence, Ticket, TicketActivityEvent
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
def diag_settings() -> Settings:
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
def diag_engine() -> Generator[Engine, None, None]:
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
def session_factory(diag_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=diag_engine,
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
    diag_settings: Settings,
) -> Generator[TestClient, None, None]:
    get_settings.cache_clear()
    app = create_app(settings_override=diag_settings)

    def _override_db() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: diag_settings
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
    role_key: RoleKey = RoleKey.PRODUCT_SUPPORT_ENGINEER,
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


def _login(client: TestClient, email: str) -> str:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword!123"},
    )
    assert resp.status_code == 200
    csrf_resp = client.get("/api/v1/auth/csrf")
    assert csrf_resp.status_code == 200
    return str(csrf_resp.json()["csrf_token"])


def _enroll_device(client: TestClient, csrf: str, *, name: str) -> tuple[str, str]:
    code_resp = client.post(
        "/api/v1/internal/agents/enrollment-codes",
        headers={"X-CSRF-Token": csrf},
        json={"device_name_hint": name},
    )
    assert code_resp.status_code == 201
    enroll_resp = client.post(
        "/api/v1/agent/enroll",
        json={
            "enrollment_code": code_resp.json()["enrollment_code"],
            "device_name": name,
            "os_family": "Windows",
            "os_version": "11",
            "agent_version": "0.6.0",
            "capabilities": ["agent.health", "diagnostic.log_pattern_analysis"],
        },
    )
    assert enroll_resp.status_code == 201
    return str(enroll_resp.json()["device_id"]), str(enroll_resp.json()["device_token"])


def test_diagnostic_authorization_target_policy_and_parameter_validation(
    client: TestClient,
    db_session: Session,
    diag_settings: Settings,
) -> None:
    org_a, cust_a = _create_customer(
        db_session, diag_settings, email="cust.a@m07.test", slug="m07-org-a"
    )
    org_b, cust_b = _create_customer(
        db_session, diag_settings, email="cust.b@m07.test", slug="m07-org-b"
    )
    admin = _create_internal(
        db_session, diag_settings, email="admin@m07.test", role_key=RoleKey.PLATFORM_ADMIN
    )
    pse_granted = _create_internal(db_session, diag_settings, email="pse1@m07.test")
    _create_internal(db_session, diag_settings, email="pse2@m07.test")

    ticket_a = Ticket(
        organization_id=org_a.id,
        created_by_user_id=cust_a.id,
        reference="NT-7001",
        title="Health check failure",
        description="Endpoint returns 502",
        product_service="Edge",
        category=TicketCategory.INTEGRATION.value,
        impact=TicketImpact.HIGH.value,
        status=TicketStatus.OPEN.value,
        priority=TicketPriority.HIGH.value,
    )
    ticket_b = Ticket(
        organization_id=org_b.id,
        created_by_user_id=cust_b.id,
        reference="NT-7002",
        title="Beta issue",
        description="Beta",
        product_service="Edge",
        category=TicketCategory.BUG.value,
        impact=TicketImpact.LOW.value,
        status=TicketStatus.OPEN.value,
        priority=TicketPriority.NORMAL.value,
    )
    db_session.add_all([ticket_a, ticket_b])
    grant_internal_support_access(
        db_session,
        organization_id=org_a.id,
        target_user_id=pse_granted.id,
        granted_by_user_id=admin.id,
        reason="M07 diagnostics",
        expires_at=utc_now() + timedelta(hours=4),
    )
    db_session.commit()

    # 1. Customer cannot list capabilities or create diagnostic jobs
    cust_csrf = _login(client, "cust.a@m07.test")
    assert client.get("/api/v1/internal/diagnostics/capabilities").status_code == 403
    assert (
        client.post(
            f"/api/v1/internal/tickets/{ticket_a.id}/diagnostic-jobs",
            headers={"X-CSRF-Token": cust_csrf},
            json={
                "device_id": str(uuid.uuid4()),
                "capability_id": "diagnostic.log_pattern_analysis",
                "parameters": {"log_excerpt": "502 Bad Gateway"},
            },
        ).status_code
        == 403
    )

    # Enroll device as pse_granted
    pse_csrf = _login(client, "pse1@m07.test")
    device_id, _ = _enroll_device(client, pse_csrf, name="PSE1-BOX")

    # 2. PSE without support grant is denied
    nogrant_csrf = _login(client, "pse2@m07.test")
    assert (
        client.post(
            f"/api/v1/internal/tickets/{ticket_a.id}/diagnostic-jobs",
            headers={"X-CSRF-Token": nogrant_csrf},
            json={
                "device_id": device_id,
                "capability_id": "diagnostic.log_pattern_analysis",
                "parameters": {"log_excerpt": "502"},
            },
        ).status_code
        == 403
    )

    # Re-login as pse_granted
    pse_csrf = _login(client, "pse1@m07.test")

    # 3. Ticket from ungranted org_b is not accessible
    assert (
        client.post(
            f"/api/v1/internal/tickets/{ticket_b.id}/diagnostic-jobs",
            headers={"X-CSRF-Token": pse_csrf},
            json={
                "device_id": device_id,
                "capability_id": "diagnostic.log_pattern_analysis",
                "parameters": {"log_excerpt": "502"},
            },
        ).status_code
        == 404
    )

    # 4. Unsupported capability rejected
    assert (
        client.post(
            f"/api/v1/internal/tickets/{ticket_a.id}/diagnostic-jobs",
            headers={"X-CSRF-Token": pse_csrf},
            json={
                "device_id": device_id,
                "capability_id": "shell.exec",
                "parameters": {},
            },
        ).status_code
        == 400
    )

    # 5. Arbitrary command/script fields rejected
    assert (
        client.post(
            f"/api/v1/internal/tickets/{ticket_a.id}/diagnostic-jobs",
            headers={"X-CSRF-Token": pse_csrf},
            json={
                "device_id": device_id,
                "capability_id": "diagnostic.log_pattern_analysis",
                "parameters": {"log_excerpt": "ok", "command": "whoami"},
            },
        ).status_code
        == 400
    )

    # 6. Target policy rejects loopback, metadata, private IPs, and HTTP URLs
    for bad_url in (
        "http://example.com/health",
        "https://user:pass@example.com/health",
        "https://127.0.0.1/health",
        "https://169.254.169.254/latest/meta-data",
        "https://10.0.0.5/health",
        "https://service.internal/health",
    ):
        resp = client.post(
            f"/api/v1/internal/tickets/{ticket_a.id}/diagnostic-jobs",
            headers={"X-CSRF-Token": pse_csrf},
            json={
                "device_id": device_id,
                "capability_id": "diagnostic.http_health_check",
                "parameters": {"url": bad_url, "method": "HEAD"},
            },
        )
        assert resp.status_code in (400, 403), f"Expected rejection for {bad_url}"

    # Admin policy allows explicit private target
    db_session.add(
        OrganizationDiagnosticTargetPolicy(
            organization_id=org_a.id,
            allowed_hostname="10.0.0.5",
            allowed_ports_json=[443],
            allow_private_network=True,
            created_by_user_id=admin.id,
        )
    )
    db_session.commit()
    allowed_private = client.post(
        f"/api/v1/internal/tickets/{ticket_a.id}/diagnostic-jobs",
        headers={"X-CSRF-Token": pse_csrf},
        json={
            "device_id": device_id,
            "capability_id": "diagnostic.http_health_check",
            "parameters": {"url": "https://10.0.0.5/health", "method": "HEAD"},
        },
    )
    assert allowed_private.status_code == 201


def test_job_lifecycle_atomic_claim_replay_expiry_evidence_and_isolation(
    client: TestClient,
    db_session: Session,
    diag_settings: Settings,
) -> None:
    org_a, cust_a = _create_customer(
        db_session, diag_settings, email="cust.life@m07.test", slug="m07-life-a"
    )
    admin = _create_internal(
        db_session, diag_settings, email="admin.life@m07.test", role_key=RoleKey.PLATFORM_ADMIN
    )
    pse_1 = _create_internal(db_session, diag_settings, email="pse.life1@m07.test")
    pse_2 = _create_internal(db_session, diag_settings, email="pse.life2@m07.test")

    ticket_a = Ticket(
        organization_id=org_a.id,
        created_by_user_id=cust_a.id,
        reference="NT-7100",
        title="TLS / Log issue",
        description="502 errors",
        product_service="Gateway",
        category=TicketCategory.BUG.value,
        impact=TicketImpact.HIGH.value,
        status=TicketStatus.OPEN.value,
        priority=TicketPriority.HIGH.value,
    )
    db_session.add(ticket_a)
    for pse in (pse_1, pse_2):
        grant_internal_support_access(
            db_session,
            organization_id=org_a.id,
            target_user_id=pse.id,
            granted_by_user_id=admin.id,
            reason="M07 lifecycle",
            expires_at=utc_now() + timedelta(hours=4),
        )
    db_session.commit()

    csrf_2 = _login(client, "pse.life2@m07.test")
    dev2_id, dev2_token = _enroll_device(client, csrf_2, name="DEV-2")

    csrf_1 = _login(client, "pse.life1@m07.test")
    dev1_id, dev1_token = _enroll_device(client, csrf_1, name="DEV-1")

    # Queue a valid log analysis job for DEV-1
    create_resp = client.post(
        f"/api/v1/internal/tickets/{ticket_a.id}/diagnostic-jobs",
        headers={"X-CSRF-Token": csrf_1},
        json={
            "device_id": dev1_id,
            "capability_id": "diagnostic.log_pattern_analysis",
            "parameters": {"log_excerpt": "HTTP 502 upstream timed out", "rule_set": "all"},
        },
    )
    assert create_resp.status_code == 201
    job_id = create_resp.json()["id"]
    assert create_resp.json()["status"] == AgentJobStatus.QUEUED.value

    dev1_headers = {"Authorization": f"Bearer {dev1_token}"}
    dev2_headers = {"Authorization": f"Bearer {dev2_token}"}

    # DEV-2 cannot claim DEV-1's job
    assert (
        client.post(f"/api/v1/agent/jobs/{job_id}/claim", headers=dev2_headers).status_code == 403
    )

    # Atomic claim via /jobs/next
    poll_1 = client.get("/api/v1/agent/jobs/next", headers=dev1_headers)
    assert poll_1.status_code == 200
    assert poll_1.json()["job"]["job_id"] == job_id
    assert poll_1.json()["job"]["status"] == "claimed"

    # Duplicate poll and duplicate claim do not re-claim the same job
    poll_2 = client.get("/api/v1/agent/jobs/next", headers=dev1_headers)
    assert poll_2.status_code == 200
    assert poll_2.json()["job"] is None
    assert (
        client.post(f"/api/v1/agent/jobs/{job_id}/claim", headers=dev1_headers).status_code == 400
    )

    # Invalid state transition (cannot jump to succeeded? actually claimed -> validating -> running)
    assert (
        client.post(
            f"/api/v1/agent/jobs/{job_id}/status",
            headers=dev1_headers,
            json={"status": "validating", "sandbox_provider": "docker"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/agent/jobs/{job_id}/status",
            headers=dev1_headers,
            json={"status": "running", "sandbox_provider": "docker"},
        ).status_code
        == 200
    )

    # Oversized result rejected (> 65536 bytes)
    oversized = client.post(
        f"/api/v1/agent/jobs/{job_id}/result",
        headers=dev1_headers,
        json={
            "status": "succeeded",
            "duration_ms": 120,
            "sandbox_provider": "docker",
            "output": {"blob": "x" * 70_000},
        },
    )
    assert oversized.status_code == 400

    # DEV-2 cannot submit result for DEV-1's job
    assert (
        client.post(
            f"/api/v1/agent/jobs/{job_id}/result",
            headers=dev2_headers,
            json={"status": "succeeded", "duration_ms": 10, "output": {"ok": True}},
        ).status_code
        == 403
    )

    # Submit valid result with secret that must be redacted
    ok_result = client.post(
        f"/api/v1/agent/jobs/{job_id}/result",
        headers=dev1_headers,
        json={
            "status": "succeeded",
            "duration_ms": 145,
            "sandbox_provider": "docker",
            "image_digest": "sha256:" + "a" * 64,
            "output": {
                "total_matches": 1,
                "note": "Authorization: Bearer super_secret_token_abc",
            },
        },
    )
    assert ok_result.status_code == 200
    res_body = ok_result.json()
    assert res_body["status"] == "succeeded"
    assert res_body["evidence_id"] is not None
    assert "super_secret_token_abc" not in ok_result.text

    # Replay result submission is rejected
    replay_resp = client.post(
        f"/api/v1/agent/jobs/{job_id}/result",
        headers=dev1_headers,
        json={"status": "succeeded", "duration_ms": 145, "output": {"total_matches": 1}},
    )
    assert replay_resp.status_code == 400

    # Verify internal-only InvestigationEvidence & TicketActivityEvent were created
    ev = db_session.scalar(
        select(InvestigationEvidence).where(
            InvestigationEvidence.id == uuid.UUID(res_body["evidence_id"])
        )
    )
    assert ev is not None
    assert ev.visibility == "internal_only"
    assert "super_secret_token_abc" not in ev.content

    # Customer ticket API never exposes internal diagnostic results or evidence
    _login(client, "cust.life@m07.test")
    cust_ticket = client.get(f"/api/v1/organizations/{org_a.id}/tickets/{ticket_a.id}")
    assert cust_ticket.status_code == 200
    assert "diagnostic.log_pattern_analysis" not in cust_ticket.text
    assert "super_secret_token_abc" not in cust_ticket.text

    # Failed / sandbox_unavailable job does NOT fabricate InvestigationEvidence
    csrf_1 = _login(client, "pse.life1@m07.test")
    fail_job_resp = client.post(
        f"/api/v1/internal/tickets/{ticket_a.id}/diagnostic-jobs",
        headers={"X-CSRF-Token": csrf_1},
        json={
            "device_id": dev1_id,
            "capability_id": "diagnostic.log_pattern_analysis",
            "parameters": {"log_excerpt": "test"},
        },
    )
    fail_job_id = fail_job_resp.json()["id"]
    claim_fail = client.post(
        f"/api/v1/agent/jobs/{fail_job_id}/claim", headers=dev1_headers
    )
    assert claim_fail.status_code == 200
    fail_submit = client.post(
        f"/api/v1/agent/jobs/{fail_job_id}/result",
        headers=dev1_headers,
        json={
            "status": "sandbox_unavailable",
            "duration_ms": 0,
            "sandbox_provider": "docker",
            "error_code": "SANDBOX_UNAVAILABLE",
            "error_message": "Docker daemon not running",
        },
    )
    assert fail_submit.status_code == 200
    assert fail_submit.json()["evidence_id"] is None

    # Expired job cannot be claimed
    exp_job_resp = client.post(
        f"/api/v1/internal/tickets/{ticket_a.id}/diagnostic-jobs",
        headers={"X-CSRF-Token": csrf_1},
        json={
            "device_id": dev1_id,
            "capability_id": "diagnostic.log_pattern_analysis",
            "parameters": {"log_excerpt": "exp"},
        },
    )
    exp_job_id = exp_job_resp.json()["id"]
    exp_row = db_session.scalar(
        select(DiagnosticAgentJob).where(DiagnosticAgentJob.id == uuid.UUID(exp_job_id))
    )
    assert exp_row is not None
    exp_row.expires_at = utc_now() - timedelta(minutes=1)
    db_session.commit()
    assert (
        client.post(f"/api/v1/agent/jobs/{exp_job_id}/claim", headers=dev1_headers).status_code
        == 400
    )

    # Cancel queued job, then verify revoked device cannot claim or submit
    cancel_job_resp = client.post(
        f"/api/v1/internal/tickets/{ticket_a.id}/diagnostic-jobs",
        headers={"X-CSRF-Token": csrf_1},
        json={
            "device_id": dev1_id,
            "capability_id": "diagnostic.log_pattern_analysis",
            "parameters": {"log_excerpt": "cancel-me"},
        },
    )
    cancel_job_id = cancel_job_resp.json()["id"]
    cancel_res = client.post(
        f"/api/v1/internal/diagnostic-jobs/{cancel_job_id}/cancel",
        headers={"X-CSRF-Token": csrf_1},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"

    # Revoke DEV-1 -> cannot claim or submit
    queued_job_resp = client.post(
        f"/api/v1/internal/tickets/{ticket_a.id}/diagnostic-jobs",
        headers={"X-CSRF-Token": csrf_1},
        json={
            "device_id": dev1_id,
            "capability_id": "diagnostic.log_pattern_analysis",
            "parameters": {"log_excerpt": "revoked"},
        },
    )
    queued_job_id = queued_job_resp.json()["id"]
    assert (
        client.post(
            f"/api/v1/internal/agents/{dev1_id}/revoke",
            headers={"X-CSRF-Token": csrf_1},
        ).status_code
        == 200
    )
    assert (
        client.post(f"/api/v1/agent/jobs/{queued_job_id}/claim", headers=dev1_headers).status_code
        == 401
    )

    # Verify audit events recorded
    audit_types = set(
        db_session.scalars(select(AuthAuditEvent.event_type)).all()
    )
    assert AuthEventType.DIAGNOSTIC_JOB_CREATED.value in audit_types
    assert AuthEventType.DIAGNOSTIC_JOB_CLAIMED.value in audit_types
    assert AuthEventType.DIAGNOSTIC_JOB_STARTED.value in audit_types
    assert AuthEventType.DIAGNOSTIC_JOB_COMPLETED.value in audit_types
    assert AuthEventType.DIAGNOSTIC_SANDBOX_UNAVAILABLE.value in audit_types
    assert AuthEventType.DIAGNOSTIC_JOB_CANCELLED.value in audit_types

    # Verify timeline activity recorded
    tl_types = set(db_session.scalars(select(TicketActivityEvent.event_type)).all())
    assert "diagnostic_job_created" in tl_types
    assert "diagnostic_job_completed" in tl_types
    assert "diagnostic_job_failed" in tl_types
    assert "diagnostic_job_cancelled" in tl_types
