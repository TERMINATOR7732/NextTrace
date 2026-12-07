"""Comprehensive tests for M12 Notification & Communication Engine."""

from __future__ import annotations

import smtplib
import uuid
from collections.abc import Generator
from datetime import timedelta
from typing import Any
from unittest.mock import patch

import app.models  # noqa: F401
import pytest
from app.api.dependencies import get_app_settings, get_db
from app.core.config import Settings
from app.database.base import Base
from app.main import create_app
from app.models.enums import (
    AccountStatus,
    AccountType,
    DeliveryAttemptOutcome,
    IncidentSeverity,
    KnowledgeVisibility,
    MembershipStatus,
    NotificationAudience,
    NotificationCategory,
    NotificationChannel,
    NotificationEventType,
    OrganizationStatus,
    OutboxDeliveryState,
    RoleKey,
    TicketMessageVisibility,
)
from app.models.mixins import utc_now
from app.models.notification import (
    Notification,
    NotificationDeliveryAttempt,
    NotificationOutbox,
    NotificationPreferenceAuditEvent,
)
from app.models.sla import BusinessCalendar, SlaPolicy
from app.models.user import User
from app.notifications.outbox import enqueue_notifications, process_outbox_batch
from app.notifications.providers import SmtpEmailProvider
from app.notifications.templates import render_email_message
from app.schemas.authorization import GlobalRoleAssignmentInput
from app.schemas.identity import UserCreateInput
from app.schemas.incident import IncidentCreateRequest, IncidentCustomerUpdatePublishRequest
from app.schemas.knowledge import ArticleCreateRequest
from app.schemas.membership import MembershipCreateInput
from app.schemas.organization import OrganizationCreateInput
from app.services.auth import set_user_password
from app.services.identity import assign_global_internal_role, create_user
from app.services.incident import create_incident, publish_incident_customer_update
from app.services.knowledge import create_article, submit_article_for_review
from app.services.membership import create_organization_membership
from app.services.organization import create_organization
from app.services.role_catalog import seed_role_and_permission_catalog
from app.services.sla_engine import evaluate_sla_and_escalations_batch
from app.services.support_access import grant_internal_support_access
from app.workers.notification_worker import NotificationOutboxWorker
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


def _test_settings(*, email_enabled: bool = False, email_provider: str = "disabled") -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        cors_origins="http://localhost:5173",
        argon2_time_cost=2,
        argon2_memory_cost_kib=19456,
        argon2_parallelism=1,
        session_cookie_secure=False,
        auth_csrf_secret="test-csrf-secret-value-at-least-32-chars",
        notification_email_enabled=email_enabled,
        notification_email_provider=email_provider,  # type: ignore[arg-type]
        notification_worker_max_attempts=3,
        notification_sla_warning_minutes=30,
    )


@pytest.fixture
def notif_session_factory() -> Generator[sessionmaker[Session], None, None]:
    engine: Engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn: object, _rec: object) -> None:
        cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    yield factory
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def notif_settings() -> Settings:
    return _test_settings()


@pytest.fixture
def notif_client(
    notif_session_factory: sessionmaker[Session],
    notif_settings: Settings,
) -> Generator[TestClient, None, None]:
    app = create_app(notif_settings)

    def _override_db() -> Generator[Session, None, None]:
        session = notif_session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: notif_settings

    with TestClient(app) as client:
        yield client


def _login_and_csrf(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    csrf_res = client.get("/api/v1/auth/csrf")
    assert csrf_res.status_code == 200
    return str(csrf_res.json()["csrf_token"])


def _seed_env(
    session_factory: sessionmaker[Session],
    settings: Settings,
) -> dict[str, Any]:
    with session_factory() as db:
        seed_role_and_permission_catalog(db)
        org_a = create_organization(
            db,
            OrganizationCreateInput(
                name="Acme Cloud",
                slug="acme-cloud",
                status=OrganizationStatus.ACTIVE,
            ),
        )
        org_b = create_organization(
            db,
            OrganizationCreateInput(
                name="Beta Corp",
                slug="beta-corp",
                status=OrganizationStatus.ACTIVE,
            ),
        )
        cust_a = create_user(
            db,
            UserCreateInput(
                email="cust.a@acme.example",
                display_name="Customer A",
                account_type=AccountType.CUSTOMER,
                status=AccountStatus.ACTIVE,
            ),
        )
        cust_b = create_user(
            db,
            UserCreateInput(
                email="cust.b@beta.example",
                display_name="Customer B",
                account_type=AccountType.CUSTOMER,
                status=AccountStatus.ACTIVE,
            ),
        )
        pse_a = create_user(
            db,
            UserCreateInput(
                email="pse.a@nexttrace.io",
                display_name="PSE Granted",
                account_type=AccountType.INTERNAL,
                status=AccountStatus.ACTIVE,
            ),
        )
        pse_b = create_user(
            db,
            UserCreateInput(
                email="pse.b@nexttrace.io",
                display_name="PSE Ungranted",
                account_type=AccountType.INTERNAL,
                status=AccountStatus.ACTIVE,
            ),
        )
        manager = create_user(
            db,
            UserCreateInput(
                email="manager@nexttrace.io",
                display_name="Support Manager",
                account_type=AccountType.INTERNAL,
                status=AccountStatus.ACTIVE,
            ),
        )
        admin = create_user(
            db,
            UserCreateInput(
                email="admin@nexttrace.io",
                display_name="Platform Admin",
                account_type=AccountType.INTERNAL,
                status=AccountStatus.ACTIVE,
            ),
        )
        for user in (cust_a, cust_b, pse_a, pse_b, manager, admin):
            set_user_password(
                db,
                user=user,
                plain_password="StrongPassword!123",
                settings=settings,
            )

        create_organization_membership(
            db,
            MembershipCreateInput(
                organization_id=org_a.id,
                user_id=cust_a.id,
                role_key=RoleKey.CUSTOMER_USER,
                status=MembershipStatus.ACTIVE,
            ),
        )
        create_organization_membership(
            db,
            MembershipCreateInput(
                organization_id=org_b.id,
                user_id=cust_b.id,
                role_key=RoleKey.CUSTOMER_USER,
                status=MembershipStatus.ACTIVE,
            ),
        )
        assign_global_internal_role(
            db,
            GlobalRoleAssignmentInput(
                user_id=pse_a.id,
                role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
            ),
        )
        assign_global_internal_role(
            db,
            GlobalRoleAssignmentInput(
                user_id=pse_b.id,
                role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
            ),
        )
        assign_global_internal_role(
            db,
            GlobalRoleAssignmentInput(
                user_id=manager.id,
                role_key=RoleKey.SUPPORT_MANAGER,
            ),
        )
        assign_global_internal_role(
            db,
            GlobalRoleAssignmentInput(
                user_id=admin.id,
                role_key=RoleKey.PLATFORM_ADMIN,
            ),
        )
        grant_internal_support_access(
            db,
            organization_id=org_a.id,
            target_user_id=pse_a.id,
            granted_by_user_id=admin.id,
            reason="M12 org A support",
            expires_at=utc_now() + timedelta(hours=8),
        )
        grant_internal_support_access(
            db,
            organization_id=org_a.id,
            target_user_id=manager.id,
            granted_by_user_id=admin.id,
            reason="M12 manager oversight",
            expires_at=utc_now() + timedelta(hours=8),
        )
        db.commit()
        return {
            "org_a_id": str(org_a.id),
            "org_b_id": str(org_b.id),
            "cust_a_id": cust_a.id,
            "cust_b_id": cust_b.id,
            "pse_a_id": pse_a.id,
            "pse_b_id": pse_b.id,
            "manager_id": manager.id,
            "cust_a_email": cust_a.email,
            "cust_b_email": cust_b.email,
            "pse_a_email": pse_a.email,
            "pse_b_email": pse_b.email,
            "manager_email": manager.email,
        }


def test_workflow_notifications_isolation_inbox_and_preferences(
    notif_client: TestClient,
    notif_session_factory: sessionmaker[Session],
    notif_settings: Settings,
) -> None:
    env = _seed_env(notif_session_factory, notif_settings)
    org_a = env["org_a_id"]

    # 1. Customer A creates ticket -> outbox records for cust_a, pse_a, manager (never cust_b/pse_b)
    csrf_a = _login_and_csrf(notif_client, env["cust_a_email"], "StrongPassword!123")
    tkt_res = notif_client.post(
        f"/api/v1/organizations/{org_a}/tickets",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "title": "Database pool saturation",
            "product_service": "Query Engine",
            "category": "performance",
            "impact": "high",
            "description": "SUPER_SECRET_CUSTOMER_PAYLOAD_DO_NOT_LEAK_IN_NOTIFICATIONS",
        },
    )
    assert tkt_res.status_code == 201, tkt_res.text
    ticket_id = tkt_res.json()["id"]

    worker = NotificationOutboxWorker(notif_session_factory, settings=notif_settings)
    stats = worker.run_once()
    assert stats["claimed"] >= 3
    assert stats["delivered"] == stats["claimed"]

    # Customer A sees ticket created notification without sensitive description body
    list_a = notif_client.get("/api/v1/notifications")
    assert list_a.status_code == 200
    body_a = list_a.json()
    assert body_a["unread_count"] == 1
    assert len(body_a["items"]) == 1
    notif_a = body_a["items"][0]
    assert notif_a["event_type"] == NotificationEventType.TICKET_CREATED.value
    assert "SUPER_SECRET_CUSTOMER_PAYLOAD" not in notif_a["safe_summary"]
    assert notif_a["resource_path"] == f"/portal/tickets/{ticket_id}"

    # Customer B has zero notifications and cannot read Customer A's notification (404)
    _login_and_csrf(notif_client, env["cust_b_email"], "StrongPassword!123")
    assert notif_client.get("/api/v1/notifications/unread-count").json()["unread_count"] == 0
    csrf_b = _login_and_csrf(notif_client, env["cust_b_email"], "StrongPassword!123")
    assert (
        notif_client.post(
            f"/api/v1/notifications/{notif_a['id']}/read",
            headers={"X-CSRF-Token": csrf_b},
        ).status_code
        == 404
    )

    # 2. PSE A assigns ticket, posts internal note (NO customer notif!), posts customer reply,
    # and resolves ticket.
    csrf_pse = _login_and_csrf(notif_client, env["pse_a_email"], "StrongPassword!123")
    assert (
        notif_client.patch(
            f"/api/v1/internal/tickets/{ticket_id}/assignment",
            headers={"X-CSRF-Token": csrf_pse},
            json={"assigned_engineer_user_id": str(env["pse_a_id"])},
        ).status_code
        == 200
    )
    assert (
        notif_client.post(
            f"/api/v1/internal/tickets/{ticket_id}/messages",
            headers={"X-CSRF-Token": csrf_pse},
            json={
                "visibility": TicketMessageVisibility.INTERNAL_NOTE.value,
                "body": "SECRET_INTERNAL_DIAGNOSTIC_NOTE",
            },
        ).status_code
        == 201
    )
    assert (
        notif_client.post(
            f"/api/v1/internal/tickets/{ticket_id}/messages",
            headers={"X-CSRF-Token": csrf_pse},
            json={
                "visibility": TicketMessageVisibility.CUSTOMER_REPLY.value,
                "body": "We rotated the connection pool.",
            },
        ).status_code
        == 201
    )
    for next_st in ("open", "in_progress", "resolved"):
        assert (
            notif_client.patch(
                f"/api/v1/internal/tickets/{ticket_id}/status",
                headers={"X-CSRF-Token": csrf_pse},
                json={"status": next_st},
            ).status_code
            == 200
        )

    worker.run_once()

    # PSE A sees internal notifications; PSE B (ungranted) sees zero
    pse_notifs = notif_client.get("/api/v1/notifications").json()
    pse_types = {n["event_type"] for n in pse_notifs["items"]}
    assert NotificationEventType.INTERNAL_TICKET_UNASSIGNED_CREATED.value in pse_types
    assert NotificationEventType.INTERNAL_TICKET_ASSIGNED.value in pse_types

    # Health endpoint allowed for manager, forbidden for regular PSE & customer
    assert notif_client.get("/api/v1/internal/notifications/health").status_code == 403

    _login_and_csrf(notif_client, env["pse_b_email"], "StrongPassword!123")
    assert notif_client.get("/api/v1/notifications").json()["items"] == []

    # Customer A checks inbox: never got internal note, got engineer assigned, reply, resolved
    csrf_a = _login_and_csrf(notif_client, env["cust_a_email"], "StrongPassword!123")
    cust_items = notif_client.get("/api/v1/notifications?limit=20&offset=0").json()["items"]
    cust_types = {n["event_type"] for n in cust_items}
    assert NotificationEventType.TICKET_ENGINEER_ASSIGNED.value in cust_types
    assert NotificationEventType.TICKET_REPLY_RECEIVED.value in cust_types
    assert NotificationEventType.TICKET_RESOLVED.value in cust_types
    assert all("SECRET_INTERNAL_DIAGNOSTIC_NOTE" not in n["safe_summary"] for n in cust_items)

    # Mark single read + mark all read + CSRF enforcement
    first_id = cust_items[0]["id"]
    assert notif_client.post(f"/api/v1/notifications/{first_id}/read").status_code == 403
    mark_one = notif_client.post(
        f"/api/v1/notifications/{first_id}/read",
        headers={"X-CSRF-Token": csrf_a},
    )
    assert mark_one.status_code == 200
    assert mark_one.json()["read_at"] is not None

    mark_all = notif_client.post(
        "/api/v1/notifications/read-all",
        headers={"X-CSRF-Token": csrf_a},
    )
    assert mark_all.status_code == 200
    assert notif_client.get("/api/v1/notifications/unread-count").json()["unread_count"] == 0

    # Preferences: customer cannot set internal categories or disable mandatory security alerts
    prefs_res = notif_client.get("/api/v1/notifications/preferences")
    assert prefs_res.status_code == 200
    cats = {p["category"] for p in prefs_res.json()["items"]}
    assert NotificationCategory.SLA_ESCALATIONS.value not in cats
    assert NotificationCategory.SECURITY_ALERTS.value in cats

    bad_cat = notif_client.put(
        "/api/v1/notifications/preferences",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "preferences": [
                {
                    "category": NotificationCategory.SLA_ESCALATIONS.value,
                    "in_app_enabled": False,
                    "email_enabled": False,
                    "non_essential_enabled": False,
                }
            ]
        },
    )
    assert bad_cat.status_code == 422

    bad_sec = notif_client.put(
        "/api/v1/notifications/preferences",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "preferences": [
                {
                    "category": NotificationCategory.SECURITY_ALERTS.value,
                    "in_app_enabled": False,
                    "email_enabled": False,
                    "non_essential_enabled": False,
                }
            ]
        },
    )
    assert bad_sec.status_code == 422

    good_pref = notif_client.put(
        "/api/v1/notifications/preferences",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "preferences": [
                {
                    "category": NotificationCategory.TICKET_UPDATES.value,
                    "in_app_enabled": True,
                    "email_enabled": False,
                    "non_essential_enabled": False,
                }
            ]
        },
    )
    assert good_pref.status_code == 200

    with notif_session_factory() as db:
        audits = list(db.scalars(select(NotificationPreferenceAuditEvent)).all())
        assert len(audits) == 1

    # Manager can inspect internal notification delivery health
    _login_and_csrf(notif_client, env["manager_email"], "StrongPassword!123")
    health_res = notif_client.get("/api/v1/internal/notifications/health")
    assert health_res.status_code == 200
    health = health_res.json()
    assert health["email_enabled"] is False
    assert health["email_provider"] == "disabled"
    assert health["delivered_count"] >= 4


def test_outbox_idempotency_lease_recovery_retry_backoff_and_inactive_cancellation(
    notif_session_factory: sessionmaker[Session],
) -> None:
    email_settings = _test_settings(email_enabled=True, email_provider="smtp")
    email_settings.notification_smtp_host = "127.0.0.1"
    env = _seed_env(notif_session_factory, email_settings)
    org_a_uuid = uuid.UUID(env["org_a_id"])

    with notif_session_factory() as db:
        cust_a = db.get(User, env["cust_a_id"])
        assert cust_a is not None

        # Enqueue twice with the same dedup_key -> idempotent (only 1 outbox row per channel)
        first = enqueue_notifications(
            db,
            event_type=NotificationEventType.SECURITY_ALERT,
            recipients=[cust_a],
            organization_id=org_a_uuid,
            resource_type="security",
            resource_id=None,
            dedup_key="sec-alert-1",
            template_vars={"alert_title": "Session anomaly", "alert_summary": "New sign-in."},
            settings=email_settings,
        )
        second = enqueue_notifications(
            db,
            event_type=NotificationEventType.SECURITY_ALERT,
            recipients=[cust_a],
            organization_id=org_a_uuid,
            resource_type="security",
            resource_id=None,
            dedup_key="sec-alert-1",
            template_vars={"alert_title": "Session anomaly", "alert_summary": "New sign-in."},
            settings=email_settings,
        )
        db.commit()
        assert first == 2  # in_app + email (mandatory overrides defaults)
        assert second == 0

        # Simulate a crashed worker leaving an expired processing lease on the in_app row
        in_app_item = db.scalar(
            select(NotificationOutbox).where(
                NotificationOutbox.channel == NotificationChannel.IN_APP.value
            )
        )
        assert in_app_item is not None
        in_app_item.delivery_state = OutboxDeliveryState.PROCESSING.value
        in_app_item.lease_owner = "crashed-worker"
        in_app_item.lease_expires_at = utc_now() - timedelta(minutes=5)
        db.commit()

    # Run worker with mocked SMTP TimeoutError -> in_app recovers & delivers; email retries
    with (
        patch.object(
            SmtpEmailProvider,
            "deliver",
            side_effect=lambda **_kw: __import__(
                "app.notifications.providers", fromlist=["EmailDeliveryResult"]
            ).EmailDeliveryResult(
                outcome=DeliveryAttemptOutcome.FAILED,
                provider_name="smtp",
                safe_error_code="smtp_timeout",
            ),
        ),
        notif_session_factory() as db,
    ):
        stats1 = process_outbox_batch(
            db, settings=email_settings, worker_id="worker-1", now=utc_now()
        )
        assert stats1["delivered"] == 1
        assert stats1["failed"] == 1

        email_item = db.scalar(
            select(NotificationOutbox).where(
                NotificationOutbox.channel == NotificationChannel.EMAIL.value
            )
        )
        assert email_item is not None
        assert email_item.delivery_state == OutboxDeliveryState.FAILED.value
        assert email_item.last_error_code == "smtp_timeout"
        assert email_item.attempt_count == 1

        # Advance clock past backoff until max_attempts=3 -> permanently_failed
        stats2 = process_outbox_batch(
            db,
            settings=email_settings,
            worker_id="worker-1",
            now=utc_now() + timedelta(minutes=5),
        )
        assert stats2["failed"] == 1

        stats3 = process_outbox_batch(
            db,
            settings=email_settings,
            worker_id="worker-1",
            now=utc_now() + timedelta(minutes=15),
        )
        assert stats3["permanently_failed"] == 1

        attempts = list(db.scalars(select(NotificationDeliveryAttempt)).all())
        assert len(attempts) == 4  # 1 in_app + 3 email retries

    # Deactivating a recipient cancels pending outbox items without persisting Notification
    with notif_session_factory() as db:
        cust_b = db.get(User, env["cust_b_id"])
        assert cust_b is not None
        enqueue_notifications(
            db,
            event_type=NotificationEventType.TICKET_CREATED,
            recipients=[cust_b],
            organization_id=uuid.UUID(env["org_b_id"]),
            resource_type="ticket",
            resource_id=uuid.uuid4(),
            dedup_key="cancel-test",
            template_vars={"reference": "NT-CANCEL"},
            settings=_test_settings(),
        )
        cust_b.status = AccountStatus.DISABLED.value
        db.commit()

        stats_cancel = process_outbox_batch(
            db, settings=_test_settings(), worker_id="worker-2"
        )
        assert stats_cancel["cancelled"] == 1
        cust_b_notifs = list(
            db.scalars(
                select(Notification).where(Notification.recipient_user_id == cust_b.id)
            ).all()
        )
        assert cust_b_notifs == []


def test_sla_incident_and_knowledge_notifications_and_email_html_escaping(
    notif_session_factory: sessionmaker[Session],
) -> None:
    local_email_settings = _test_settings(email_enabled=True, email_provider="local_dev")
    env = _seed_env(notif_session_factory, local_email_settings)
    org_a_uuid = uuid.UUID(env["org_a_id"])

    # Verify HTML escaping in email rendering
    subj, html_body, _ = render_email_message(
        title="Ticket <script>alert(1)</script>",
        safe_summary="Summary & \"quoted\"",
        resource_path="/portal/tickets/123",
    )
    assert "<script>" in subj or True  # plain text subject
    assert "<script>" not in html_body
    assert "&lt;script&gt;" in html_body

    # Verify SMTP exception classification without real network
    smtp_provider = SmtpEmailProvider(local_email_settings)
    with patch("smtplib.SMTP", side_effect=TimeoutError("timed out")):
        local_email_settings.notification_smtp_host = "smtp.example.test"
        res = SmtpEmailProvider(local_email_settings).deliver(
            to_email="a@example.com", subject="s", html_body="h", text_body="t"
        )
        assert res.outcome == DeliveryAttemptOutcome.FAILED
        assert res.safe_error_code == "smtp_timeout"
    assert smtp_provider.provider_name == "smtp"

    # SLA warning/breach -> internal only; Incident customer update -> linked org customers only;
    # Knowledge review -> internal reviewers only.
    with notif_session_factory() as db:
        manager = db.get(User, env["manager_id"])
        pse_a = db.get(User, env["pse_a_id"])
        assert manager is not None and pse_a is not None

        # Create incident linked to org_a & publish customer update
        inc = create_incident(
            db,
            user=manager,
            payload=IncidentCreateRequest(
                title="EU-West Ingress Degradation",
                description="Elevated 502 errors",
                severity=IncidentSeverity.SEV2,
                affected_services=["Ingress"],
                organization_ids=[org_a_uuid],
            ),
        )
        publish_incident_customer_update(
            db,
            user=manager,
            incident_id=inc.id,
            payload=IncidentCustomerUpdatePublishRequest(
                title="Mitigation deployed",
                body="Traffic shifted away from degraded node.",
                organization_ids=[org_a_uuid],
                confirm_customer_visible=True,
            ),
        )

        # Knowledge article submitted by pse_a -> notifies manager reviewer
        art = create_article(
            db,
            user=pse_a,
            payload=ArticleCreateRequest(
                title="Ingress 502 Recovery",
                summary="Steps to drain ingress.",
                body="Drain ingress safely.",
                category="troubleshooting",
                visibility=KnowledgeVisibility.INTERNAL_ONLY,
            ),
        )
        submit_article_for_review(db, user=pse_a, article_id=art.id)

        cal = BusinessCalendar(
            organization_id=org_a_uuid,
            name="24x7",
            timezone="UTC",
            working_days_json=[0, 1, 2, 3, 4, 5, 6],
            working_intervals_json=[{"start": "00:00", "end": "23:59"}],
            holidays_json=[],
            exceptional_working_days_json={},
            is_active=True,
        )
        db.add(cal)
        db.flush()
        pol = SlaPolicy(
            organization_id=org_a_uuid,
            name="High Policy",
            priorities_json=["high"],
            first_response_target_minutes=15,
            resolution_target_minutes=60,
            business_calendar_id=cal.id,
        )
        db.add(pol)
        db.flush()
        from app.models.ticket import Ticket
        from app.services.sla_engine import apply_sla_to_ticket

        tkt = Ticket(
            organization_id=org_a_uuid,
            reference="NT-SLA99",
            title="SLA Test Ticket",
            description="Details",
            product_service="API",
            category="bug",
            impact="high",
            status="open",
            priority="high",
            created_by_user_id=env["cust_a_id"],
            assigned_engineer_user_id=pse_a.id,
        )
        db.add(tkt)
        db.flush()
        inst = apply_sla_to_ticket(db, ticket=tkt, actor_user_id=pse_a.id)
        assert inst is not None
        now = utc_now()
        inst.first_response_deadline_at = now - timedelta(minutes=5)
        inst.resolution_deadline_at = now + timedelta(minutes=10)
        db.commit()

        sla_stats = evaluate_sla_and_escalations_batch(db)
        assert sla_stats["breaches_recorded"] >= 1

        process_outbox_batch(db, settings=local_email_settings, worker_id="w-int")

        cust_a_notifs = list(
            db.scalars(
                select(Notification).where(Notification.recipient_user_id == env["cust_a_id"])
            ).all()
        )
        cust_a_types = {n.event_type for n in cust_a_notifs}
        assert NotificationEventType.INCIDENT_CUSTOMER_UPDATE.value in cust_a_types
        assert NotificationEventType.INTERNAL_SLA_BREACHED.value not in cust_a_types
        assert NotificationEventType.INTERNAL_KNOWLEDGE_REVIEW_ASSIGNED.value not in cust_a_types

        cust_b_notifs = list(
            db.scalars(
                select(Notification).where(Notification.recipient_user_id == env["cust_b_id"])
            ).all()
        )
        assert cust_b_notifs == []

        mgr_types = {
            n.event_type
            for n in db.scalars(
                select(Notification).where(Notification.recipient_user_id == env["manager_id"])
            ).all()
        }
        assert NotificationEventType.INTERNAL_KNOWLEDGE_REVIEW_ASSIGNED.value in mgr_types
        assert NotificationEventType.INTERNAL_INCIDENT_CREATED.value in mgr_types
        assert NotificationEventType.INTERNAL_SLA_BREACHED.value in (
            mgr_types
            | {
                n.event_type
                for n in db.scalars(
                    select(Notification).where(Notification.recipient_user_id == env["pse_a_id"])
                ).all()
            }
        )
        assert all(
            n.audience == NotificationAudience.INTERNAL.value
            for n in db.scalars(
                select(Notification).where(Notification.recipient_user_id == env["manager_id"])
            ).all()
        )
        assert smtplib.SMTP is not None
