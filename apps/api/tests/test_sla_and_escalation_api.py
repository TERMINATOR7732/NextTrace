"""Integration and security tests for M08 SLA tracking, lifecycle, and escalations."""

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
from app.models.enums import (
    AccountStatus,
    AccountType,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
    SlaClockStatus,
    TicketMessageVisibility,
    TicketPriority,
    TicketStatus,
)
from app.models.mixins import utc_now
from app.models.sla import TicketEscalation, TicketSlaInstance
from app.models.ticket import Ticket
from app.models.user import User
from app.schemas.authorization import GlobalRoleAssignmentInput
from app.schemas.identity import UserCreateInput
from app.schemas.internal_ticket import InternalTicketMessageCreateRequest
from app.schemas.membership import MembershipCreateInput
from app.schemas.organization import OrganizationCreateInput
from app.services.auth import set_user_password
from app.services.identity import assign_global_internal_role, create_user
from app.services.internal_ticket import (
    add_internal_ticket_message,
    assign_internal_ticket,
    transition_internal_ticket_status,
    update_internal_ticket_priority,
)
from app.services.membership import create_organization_membership
from app.services.organization import create_organization
from app.services.role_catalog import seed_role_and_permission_catalog
from app.services.sla_engine import evaluate_sla_and_escalations_batch
from app.services.support_access import grant_internal_support_access
from app.tenancy.service import resolve_tenant_context
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def sla_settings() -> Settings:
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
def sla_engine() -> Generator[Engine, None, None]:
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
def session_factory(sla_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=sla_engine,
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
    sla_settings: Settings,
) -> Generator[TestClient, None, None]:
    get_settings.cache_clear()
    app = create_app(settings_override=sla_settings)

    def _override_db() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: sla_settings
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
    role_key: RoleKey = RoleKey.SUPPORT_MANAGER,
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


def test_sla_lifecycle_first_response_pause_resume_recalc_escalation_and_isolation(
    client: TestClient,
    db_session: Session,
    sla_settings: Settings,
) -> None:
    org_a, cust_a = _create_customer(
        db_session, sla_settings, email="cust.a@sla.test", slug="sla-org-a"
    )
    org_b, _ = _create_customer(
        db_session, sla_settings, email="cust.b@sla.test", slug="sla-org-b"
    )
    admin = _create_internal(
        db_session, sla_settings, email="admin@sla.test", role_key=RoleKey.PLATFORM_ADMIN
    )
    mgr = _create_internal(
        db_session, sla_settings, email="mgr@sla.test", role_key=RoleKey.SUPPORT_MANAGER
    )
    pse = _create_internal(
        db_session, sla_settings, email="pse@sla.test", role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER
    )
    _create_internal(
        db_session,
        sla_settings,
        email="nogrant@sla.test",
        role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )

    for staff in (mgr, pse):
        grant_internal_support_access(
            db_session,
            organization_id=org_a.id,
            target_user_id=staff.id,
            granted_by_user_id=admin.id,
            reason="SLA management",
            expires_at=utc_now() + timedelta(hours=8),
        )
    db_session.commit()

    # 1. Customer cannot access any internal SLA or escalation endpoints
    cust_csrf = _login(client, "cust.a@sla.test")
    assert (
        client.get(f"/api/v1/internal/organizations/{org_a.id}/sla/policies").status_code == 403
    )
    assert (
        client.post(
            f"/api/v1/internal/organizations/{org_a.id}/sla/policies",
            headers={"X-CSRF-Token": cust_csrf},
            json={
                "name": "Cust Attempt",
                "priorities": ["normal"],
                "first_response_target_minutes": 60,
                "resolution_target_minutes": 240,
            },
        ).status_code
        == 403
    )
    assert client.get("/api/v1/internal/escalations").status_code == 403

    # 2. PSE (lacks support.sla.manage) cannot create calendars or policies
    pse_csrf = _login(client, "pse@sla.test")
    assert (
        client.post(
            f"/api/v1/internal/organizations/{org_a.id}/sla/calendars",
            headers={"X-CSRF-Token": pse_csrf},
            json={
                "name": "UTC",
                "timezone": "UTC",
                "working_days": [0, 1, 2, 3, 4],
                "working_intervals": [{"start": "09:00", "end": "17:00"}],
            },
        ).status_code
        == 403
    )

    # 3. Support Manager creates calendar, escalation policy, and SLA policies for org_a
    mgr_csrf = _login(client, "mgr@sla.test")

    # Invalid calendar rejected
    bad_cal = client.post(
        f"/api/v1/internal/organizations/{org_a.id}/sla/calendars",
        headers={"X-CSRF-Token": mgr_csrf},
        json={
            "name": "Bad",
            "timezone": "Invalid/Zone",
            "working_days": [0],
            "working_intervals": [{"start": "09:00", "end": "17:00"}],
        },
    )
    assert bad_cal.status_code == 400

    cal_resp = client.post(
        f"/api/v1/internal/organizations/{org_a.id}/sla/calendars",
        headers={"X-CSRF-Token": mgr_csrf},
        json={
            "name": "UTC 24x7",
            "timezone": "UTC",
            "working_days": [0, 1, 2, 3, 4, 5, 6],
            "working_intervals": [{"start": "00:00", "end": "23:59"}],
        },
    )
    assert cal_resp.status_code == 201
    cal_id = cal_resp.json()["id"]

    esc_pol_resp = client.post(
        f"/api/v1/internal/organizations/{org_a.id}/sla/escalation-policies",
        headers={"X-CSRF-Token": mgr_csrf},
        json={
            "name": "Standard Escalation",
            "levels": [
                {
                    "level_order": 1,
                    "sla_metric": "first_response",
                    "trigger_offset_minutes": -15,
                    "target_type": "assigned_pse",
                    "require_acknowledgement": True,
                },
                {
                    "level_order": 2,
                    "sla_metric": "first_response",
                    "trigger_offset_minutes": 0,
                    "target_type": "support_manager",
                    "require_acknowledgement": True,
                },
            ],
        },
    )
    assert esc_pol_resp.status_code == 201
    esc_pol_id = esc_pol_resp.json()["id"]

    pol_norm = client.post(
        f"/api/v1/internal/organizations/{org_a.id}/sla/policies",
        headers={"X-CSRF-Token": mgr_csrf},
        json={
            "name": "Normal SLA",
            "priorities": ["normal", "low"],
            "first_response_target_minutes": 60,
            "resolution_target_minutes": 240,
            "use_business_hours": True,
            "business_calendar_id": cal_id,
            "pause_on_waiting_on_customer": True,
            "escalation_policy_id": esc_pol_id,
        },
    )
    assert pol_norm.status_code == 201

    pol_urgent = client.post(
        f"/api/v1/internal/organizations/{org_a.id}/sla/policies",
        headers={"X-CSRF-Token": mgr_csrf},
        json={
            "name": "Urgent SLA",
            "priorities": ["urgent", "high"],
            "first_response_target_minutes": 30,
            "resolution_target_minutes": 120,
            "use_business_hours": False,
            "pause_on_waiting_on_customer": True,
            "escalation_policy_id": esc_pol_id,
        },
    )
    assert pol_urgent.status_code == 201

    # Cross-tenant isolation: mgr has no grant for org_b -> 403
    assert (
        client.get(f"/api/v1/internal/organizations/{org_b.id}/sla/policies").status_code == 403
    )

    # 4. Customer creates a ticket -> SLA is automatically attached
    cust_csrf = _login(client, "cust.a@sla.test")
    t_resp = client.post(
        f"/api/v1/organizations/{org_a.id}/tickets",
        headers={"X-CSRF-Token": cust_csrf},
        json={
            "title": "API latency spike",
            "description": "High p99 latency",
            "product_service": "Core API",
            "category": "performance",
            "impact": "medium",
        },
    )
    assert t_resp.status_code == 201
    ticket_id = uuid.UUID(t_resp.json()["id"])

    # Customer ticket detail does NOT expose SLA deadlines or internal SLA data
    assert "first_response_deadline_at" not in t_resp.text
    assert "Normal SLA" not in t_resp.text

    # Verify SLA instance created
    sla_inst = db_session.scalar(
        select(TicketSlaInstance).where(TicketSlaInstance.ticket_id == ticket_id)
    )
    assert sla_inst is not None
    assert sla_inst.policy_name == "Normal SLA"
    assert sla_inst.first_response_status == SlaClockStatus.ACTIVE.value

    # 5. PSE without grant cannot view ticket SLA
    _login(client, "nogrant@sla.test")
    assert client.get(f"/api/v1/internal/tickets/{ticket_id}/sla").status_code == 403

    # 6. Internal notes do NOT satisfy first response; public reply DOES
    pse_orm = db_session.get(User, pse.id)
    assert pse_orm is not None
    tenant_ctx = resolve_tenant_context(db_session, user=pse_orm, organization_id=org_a.id)
    assert tenant_ctx is not None
    ticket_obj = db_session.get(Ticket, ticket_id)
    assert ticket_obj is not None

    assign_internal_ticket(
        db_session,
        tenant_context=tenant_ctx,
        ticket=ticket_obj,
        assigned_engineer_user_id=pse.id,
    )

    add_internal_ticket_message(
        db_session,
        tenant_context=tenant_ctx,
        ticket=ticket_obj,
        payload=InternalTicketMessageCreateRequest(
            visibility=TicketMessageVisibility.INTERNAL_NOTE,
            body="Investigating logs internally.",
        ),
    )
    db_session.refresh(sla_inst)
    assert sla_inst.first_response_met_at is None
    assert sla_inst.first_response_status == SlaClockStatus.ACTIVE.value

    # Transition new -> open -> in_progress -> waiting_on_customer (pauses SLA)
    transition_internal_ticket_status(
        db_session, tenant_context=tenant_ctx, ticket=ticket_obj, new_status=TicketStatus.OPEN
    )
    transition_internal_ticket_status(
        db_session,
        tenant_context=tenant_ctx,
        ticket=ticket_obj,
        new_status=TicketStatus.IN_PROGRESS,
    )
    transition_internal_ticket_status(
        db_session,
        tenant_context=tenant_ctx,
        ticket=ticket_obj,
        new_status=TicketStatus.WAITING_ON_CUSTOMER,
    )
    db_session.refresh(sla_inst)
    assert sla_inst.is_paused is True
    assert sla_inst.resolution_status == SlaClockStatus.PAUSED.value

    # Simulate 10 minutes paused and resume -> in_progress
    sla_inst.paused_at = utc_now() - timedelta(minutes=10)
    db_session.commit()
    prev_res_deadline = sla_inst.resolution_deadline_at
    transition_internal_ticket_status(
        db_session,
        tenant_context=tenant_ctx,
        ticket=ticket_obj,
        new_status=TicketStatus.IN_PROGRESS,
    )
    db_session.refresh(sla_inst)
    assert sla_inst.is_paused is False
    assert sla_inst.accumulated_paused_seconds >= 590
    assert sla_inst.resolution_deadline_at > prev_res_deadline

    # Priority change to URGENT recalculates policy -> Urgent SLA
    update_internal_ticket_priority(
        db_session,
        tenant_context=tenant_ctx,
        ticket=ticket_obj,
        new_priority=TicketPriority.URGENT,
    )
    db_session.refresh(sla_inst)
    assert sla_inst.policy_name == "Urgent SLA"

    # 7. Escalation evaluation: simulate clock past first_response_deadline_at
    future_clock = utc_now() + timedelta(hours=2)
    stats_1 = evaluate_sla_and_escalations_batch(db_session, clock=lambda: future_clock)
    assert stats_1["breaches_recorded"] >= 1
    assert stats_1["escalations_triggered"] == 2  # level 1 & level 2

    # Idempotency: running scheduler again does NOT create duplicate escalations
    stats_2 = evaluate_sla_and_escalations_batch(db_session, clock=lambda: future_clock)
    assert stats_2["escalations_triggered"] == 0

    all_escs = list(
        db_session.scalars(
            select(TicketEscalation).where(TicketEscalation.ticket_id == ticket_id)
        ).all()
    )
    assert len(all_escs) == 2

    # 8. Manager acknowledges and resolves escalation via API
    mgr_csrf = _login(client, "mgr@sla.test")
    esc_list = client.get("/api/v1/internal/escalations")
    assert esc_list.status_code == 200
    assert len(esc_list.json()) == 2
    esc_id = esc_list.json()[0]["id"]

    ack_resp = client.post(
        f"/api/v1/internal/escalations/{esc_id}/acknowledge",
        headers={"X-CSRF-Token": mgr_csrf},
        json={"notes": "On it"},
    )
    assert ack_resp.status_code == 200
    assert ack_resp.json()["status"] == "acknowledged"

    res_resp = client.post(
        f"/api/v1/internal/escalations/{esc_id}/resolve",
        headers={"X-CSRF-Token": mgr_csrf},
        json={"notes": "Mitigated"},
    )
    assert res_resp.status_code == 200
    assert res_resp.json()["status"] == "resolved"

    # Public reply & ticket resolution complete SLA clocks
    add_internal_ticket_message(
        db_session,
        tenant_context=tenant_ctx,
        ticket=ticket_obj,
        payload=InternalTicketMessageCreateRequest(
            visibility=TicketMessageVisibility.CUSTOMER_REPLY,
            body="Root cause fixed.",
        ),
    )
    transition_internal_ticket_status(
        db_session,
        tenant_context=tenant_ctx,
        ticket=ticket_obj,
        new_status=TicketStatus.RESOLVED,
    )
    db_session.refresh(sla_inst)
    assert sla_inst.first_response_met_at is not None
    assert sla_inst.resolution_met_at is not None

    # Verify SLA summary & events endpoint
    summary_resp = client.get(f"/api/v1/internal/organizations/{org_a.id}/sla/summary")
    assert summary_resp.status_code == 200
    assert summary_resp.json()["total_tracked"] == 1

    events_resp = client.get(f"/api/v1/internal/tickets/{ticket_id}/sla/events")
    assert events_resp.status_code == 200
    assert len(events_resp.json()) >= 5
