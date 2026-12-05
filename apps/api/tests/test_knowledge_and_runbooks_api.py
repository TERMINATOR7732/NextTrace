"""Integration and security tests for M10 Knowledge Base & Runbook Management."""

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
    EvidenceCategory,
    EvidenceClassification,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
)
from app.models.ticket import InvestigationEvidence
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
def m10_settings() -> Settings:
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
def m10_engine() -> Generator[Engine, None, None]:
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
def session_factory(m10_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=m10_engine,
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
    m10_settings: Settings,
) -> Generator[TestClient, None, None]:
    get_settings.cache_clear()
    app = create_app(settings_override=m10_settings)

    def _override_db() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: m10_settings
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


def _create_internal(db: Session, settings: Settings, *, email: str, role_key: RoleKey):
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


def test_knowledge_versioning_review_visibility_and_customer_isolation(
    db_session: Session,
    client: TestClient,
    m10_settings: Settings,
) -> None:
    org_a, _cust_a = _create_customer(
        db_session, m10_settings, email="cust-a@kb.test", slug="kb-org-a"
    )
    org_b, _cust_b = _create_customer(
        db_session, m10_settings, email="cust-b@kb.test", slug="kb-org-b"
    )
    admin = _create_internal(
        db_session, m10_settings, email="admin@kb.test", role_key=RoleKey.PLATFORM_ADMIN
    )
    manager = _create_internal(
        db_session, m10_settings, email="mgr@kb.test", role_key=RoleKey.SUPPORT_MANAGER
    )
    pse = _create_internal(
        db_session, m10_settings, email="pse@kb.test", role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER
    )
    expires_at = datetime.now(UTC) + timedelta(hours=8)
    grant_internal_support_access(
        db_session,
        organization_id=org_a.id,
        target_user_id=pse.id,
        granted_by_user_id=admin.id,
        reason="KB org A",
        expires_at=expires_at,
    )
    grant_internal_support_access(
        db_session,
        organization_id=org_b.id,
        target_user_id=manager.id,
        granted_by_user_id=admin.id,
        reason="KB org B",
        expires_at=expires_at,
    )
    db_session.commit()

    # PSE creates a customer_visible draft and an internal_only draft
    pse_headers = _login_and_csrf(client, "pse@kb.test")
    pub_draft = client.post(
        "/api/v1/internal/knowledge/articles",
        headers=pse_headers,
        json={
            "title": "Fix Gateway 502 Timeout",
            "summary": "Steps to resolve upstream gateway 502 responses.",
            "body": "Check upstream TLS handshake timeout and increase keepalive.",
            "article_type": "troubleshooting_guide",
            "category": "networking",
            "product_service": "api-gateway",
            "tags": ["gateway", "502"],
            "visibility": "customer_visible",
        },
    )
    assert pub_draft.status_code == 201, pub_draft.text
    art_id = pub_draft.json()["id"]

    int_draft = client.post(
        "/api/v1/internal/knowledge/articles",
        headers=pse_headers,
        json={
            "title": "INTERNAL_ONLY_SECRET_PROCEDURE",
            "summary": "Internal cluster drain steps.",
            "body": "Use internal admin bastion only.",
            "article_type": "internal_procedure",
            "category": "ops",
            "visibility": "internal_only",
        },
    )
    assert int_draft.status_code == 201
    int_id = int_draft.json()["id"]

    # PSE submits customer_visible draft
    assert (
        client.post(
            f"/api/v1/internal/knowledge/articles/{art_id}/submit", headers=pse_headers
        ).status_code
        == 200
    )

    # Manager creates an org-B restricted article and tries to self-approve it -> 403
    mgr_headers = _login_and_csrf(client, "mgr@kb.test")
    org_b_art = client.post(
        "/api/v1/internal/knowledge/articles",
        headers=mgr_headers,
        json={
            "title": "Org B Restricted Config",
            "summary": "Org B specific SSO settings.",
            "body": "Internal Org B metadata.",
            "article_type": "configuration_guide",
            "category": "sso",
            "visibility": "organization_restricted",
            "organization_id": str(org_b.id),
        },
    )
    assert org_b_art.status_code == 201
    org_b_art_id = org_b_art.json()["id"]
    assert (
        client.post(
            f"/api/v1/internal/knowledge/articles/{org_b_art_id}/submit", headers=mgr_headers
        ).status_code
        == 200
    )
    self_approve = client.post(
        f"/api/v1/internal/knowledge/articles/{org_b_art_id}/review",
        headers=mgr_headers,
        json={"decision": "approved"},
    )
    assert self_approve.status_code == 403

    # Manager approves PSE's article, fails publish without confirmation, then publishes
    assert (
        client.post(
            f"/api/v1/internal/knowledge/articles/{art_id}/review",
            headers=mgr_headers,
            json={"decision": "approved", "review_notes": "Verified clean"},
        ).status_code
        == 200
    )
    no_confirm = client.post(
        f"/api/v1/internal/knowledge/articles/{art_id}/publish",
        headers=mgr_headers,
        json={"confirm_customer_visible": False},
    )
    assert no_confirm.status_code == 400
    pub_ok = client.post(
        f"/api/v1/internal/knowledge/articles/{art_id}/publish",
        headers=mgr_headers,
        json={"confirm_customer_visible": True},
    )
    assert pub_ok.status_code == 200
    assert pub_ok.json()["published_version_number"] == 1

    # Editing published article creates v2 draft without overwriting v1
    v2_resp = client.patch(
        f"/api/v1/internal/knowledge/articles/{art_id}",
        headers=mgr_headers,
        json={"title": "Fix Gateway 502 Timeout (Updated v2)"},
    )
    assert v2_resp.status_code == 200
    assert v2_resp.json()["latest_version_number"] == 2
    assert v2_resp.json()["latest_status"] == "draft"
    assert v2_resp.json()["published_version_number"] == 1
    assert len(v2_resp.json()["revisions"]) == 2
    v1_rev = [r for r in v2_resp.json()["revisions"] if r["version_number"] == 1][0]
    assert v1_rev["title"] == "Fix Gateway 502 Timeout"
    assert v1_rev["is_immutable"] is True

    # PSE (no grant for Org B) cannot see Org B restricted article
    _login_and_csrf(client, "pse@kb.test")
    assert client.get(f"/api/v1/internal/knowledge/articles/{org_b_art_id}").status_code == 404

    # Customer A logs in: sees ONLY v1 published customer_visible article
    cust_headers = _login_and_csrf(client, "cust-a@kb.test")
    cust_list = client.get(f"/api/v1/organizations/{org_a.id}/knowledge/articles")
    assert cust_list.status_code == 200
    assert len(cust_list.json()) == 1
    assert cust_list.json()[0]["title"] == "Fix Gateway 502 Timeout"
    assert "INTERNAL_ONLY_SECRET_PROCEDURE" not in cust_list.text

    # Customer cannot view internal article, org B article, or internal runbooks
    assert (
        client.get(f"/api/v1/organizations/{org_a.id}/knowledge/articles/{int_id}").status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/organizations/{org_a.id}/knowledge/articles/{org_b_art_id}").status_code
        == 404
    )
    assert client.get(f"/api/v1/organizations/{org_b.id}/knowledge/articles").status_code == 403
    assert client.get("/api/v1/internal/runbooks").status_code == 403

    # Customer feedback upsert (no duplicate error on update)
    fb1 = client.post(
        f"/api/v1/organizations/{org_a.id}/knowledge/articles/{art_id}/feedback",
        headers=cust_headers,
        json={"is_helpful": True, "reason": "Solved our issue"},
    )
    assert fb1.status_code == 200
    assert fb1.json()["helpful_count"] == 1
    fb2 = client.post(
        f"/api/v1/organizations/{org_a.id}/knowledge/articles/{art_id}/feedback",
        headers=cust_headers,
        json={"is_helpful": False, "is_outdated_report": True, "report_details": "Port changed"},
    )
    assert fb2.status_code == 200
    assert fb2.json()["helpful_count"] == 0
    assert fb2.json()["outdated_report_count"] == 1


def test_runbook_execution_snapshot_mandatory_steps_and_ticket_integration(
    db_session: Session,
    client: TestClient,
    m10_settings: Settings,
) -> None:
    org_a, _cust_a = _create_customer(
        db_session, m10_settings, email="cust-rb@kb.test", slug="rb-org-a"
    )
    admin = _create_internal(
        db_session, m10_settings, email="admin-rb@kb.test", role_key=RoleKey.PLATFORM_ADMIN
    )
    manager = _create_internal(
        db_session, m10_settings, email="mgr-rb@kb.test", role_key=RoleKey.SUPPORT_MANAGER
    )
    pse = _create_internal(
        db_session, m10_settings, email="pse-rb@kb.test", role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER
    )
    expires_at = datetime.now(UTC) + timedelta(hours=8)
    grant_internal_support_access(
        db_session,
        organization_id=org_a.id,
        target_user_id=pse.id,
        granted_by_user_id=admin.id,
        reason="Ticket triage",
        expires_at=expires_at,
    )
    grant_internal_support_access(
        db_session,
        organization_id=org_a.id,
        target_user_id=manager.id,
        granted_by_user_id=admin.id,
        reason="Runbook oversight",
        expires_at=expires_at,
    )
    db_session.commit()

    # Customer creates a ticket
    cust_headers = _login_and_csrf(client, "cust-rb@kb.test")
    t_resp = client.post(
        f"/api/v1/organizations/{org_a.id}/tickets",
        headers=cust_headers,
        json={
            "title": "Checkout gateway 502 error",
            "description": "Repeated 502 errors on api-gateway",
            "product_service": "api-gateway",
            "category": "bug",
            "impact": "high",
        },
    )
    assert t_resp.status_code == 201
    ticket_id = t_resp.json()["id"]

    # Add evidence containing a secret token to test redaction on ticket-to-KB draft
    ev = InvestigationEvidence(
        organization_id=org_a.id,
        ticket_id=uuid.UUID(ticket_id),
        created_by_user_id=pse.id,
        category=EvidenceCategory.LOG_EXCERPT.value,
        classification=EvidenceClassification.RELEVANT.value,
        title="Upstream log snippet",
        description="Log showing auth failure",
        content="Authorization: Bearer super-secret-token-12345 caused 502",
    )
    db_session.add(ev)
    db_session.commit()

    # Manager creates, submits; Admin approves & publishes a Runbook
    mgr_headers = _login_and_csrf(client, "mgr-rb@kb.test")
    rb_resp = client.post(
        "/api/v1/internal/runbooks",
        headers=mgr_headers,
        json={
            "title": "Recover api-gateway 502s",
            "description": "Guided recovery steps for api-gateway.",
            "category": "bug",
            "product_service": "api-gateway",
            "steps": [
                {
                    "step_order": 1,
                    "step_type": "check",
                    "title": "Check gateway health",
                    "instructions": "Inspect gateway status metrics.",
                    "is_mandatory": True,
                },
                {
                    "step_order": 2,
                    "step_type": "validation",
                    "title": "Optional cache warm",
                    "instructions": "Confirm warm cache.",
                    "is_mandatory": False,
                },
            ],
        },
    )
    assert rb_resp.status_code == 201
    rb_id = rb_resp.json()["id"]
    assert (
        client.post(f"/api/v1/internal/runbooks/{rb_id}/submit", headers=mgr_headers).status_code
        == 200
    )

    admin_headers = _login_and_csrf(client, "admin-rb@kb.test")
    assert (
        client.post(
            f"/api/v1/internal/runbooks/{rb_id}/review",
            headers=admin_headers,
            json={"decision": "approved"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/internal/runbooks/{rb_id}/publish", headers=admin_headers
        ).status_code
        == 200
    )

    # PSE checks ticket knowledge suggestions, starts runbook session pinned to v1
    pse_headers = _login_and_csrf(client, "pse-rb@kb.test")
    sug = client.get(f"/api/v1/internal/tickets/{ticket_id}/knowledge")
    assert sug.status_code == 200
    assert len(sug.json()["suggested_runbooks"]) == 1
    assert sug.json()["suggested_runbooks"][0]["is_recommendation_only"] is True

    sess_resp = client.post(
        f"/api/v1/internal/runbooks/{rb_id}/sessions",
        headers=pse_headers,
        json={"ticket_id": ticket_id},
    )
    assert sess_resp.status_code == 201
    sess_id = sess_resp.json()["id"]
    assert sess_resp.json()["runbook_version_number"] == 1

    # Mandatory step 1 cannot be skipped -> 400
    skip_mand = client.post(
        f"/api/v1/internal/runbook-sessions/{sess_id}/steps/1/skip",
        headers=pse_headers,
        json={"reason": "Want to skip"},
    )
    assert skip_mand.status_code == 400

    # Complete step 1 (user_confirmed) and skip optional step 2 with reason
    c1 = client.post(
        f"/api/v1/internal/runbook-sessions/{sess_id}/steps/1/complete",
        headers=pse_headers,
        json={"notes": "Health verified"},
    )
    assert c1.status_code == 200
    assert c1.json()["steps"][0]["validation_source"] == "user_confirmed"

    s2 = client.post(
        f"/api/v1/internal/runbook-sessions/{sess_id}/steps/2/skip",
        headers=pse_headers,
        json={"reason": "Cache already warm"},
    )
    assert s2.status_code == 200

    fin = client.post(
        f"/api/v1/internal/runbook-sessions/{sess_id}/complete",
        headers=pse_headers,
        json={"outcome_summary": "Gateway recovered"},
    )
    assert fin.status_code == 200
    assert fin.json()["status"] == "completed"

    # Resolve ticket (new -> open -> in_progress -> resolved) and draft sanitized KB article
    for next_st in ("open", "in_progress", "resolved"):
        res_t = client.patch(
            f"/api/v1/internal/tickets/{ticket_id}/status",
            headers=pse_headers,
            json={"status": next_st},
        )
        assert res_t.status_code == 200, res_t.text
    draft_kb = client.post(
        f"/api/v1/internal/tickets/{ticket_id}/knowledge/draft-article",
        headers=pse_headers,
        json={
            "title": "Gateway 502 Recovery",
            "summary": "How to recover from upstream 502 errors.",
            "resolution_summary": "Restarted upstream pool.",
            "visibility": "internal_only",
            "evidence_ids": [str(ev.id)],
        },
    )
    assert draft_kb.status_code == 201, draft_kb.text
    assert draft_kb.json()["latest_status"] == "draft"
    assert "super-secret-token-12345" not in draft_kb.json()["revisions"][0]["body"]
