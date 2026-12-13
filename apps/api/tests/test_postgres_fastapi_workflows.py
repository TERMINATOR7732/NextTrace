"""End-to-end FastAPI workflow integration tests backed by real PostgreSQL."""

from __future__ import annotations

from collections.abc import Generator
from datetime import timedelta
from pathlib import Path

import app.models  # noqa: F401
import pytest
from app.api.dependencies import get_app_settings, get_db
from app.main import create_app
from app.models.enums import (
    AccountStatus,
    AccountType,
    EvidenceCategory,
    EvidenceClassification,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
    TicketMessageVisibility,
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
from app.services.support_access import (
    grant_internal_support_access,
    revoke_internal_support_access,
)
from app.tenancy.context import bind_tenant_context, set_postgres_tenant_context
from app.workers.notification_worker import NotificationOutboxWorker
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from tests.postgres_helpers import (
    ensure_migrated_head,
    get_postgres_urls,
    make_pg_settings,
    pg_engine_and_factory,
    reset_database_data,
)

pytestmark = [pytest.mark.integration, pytest.mark.postgres]


def _login_and_csrf(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    csrf = client.get("/api/v1/auth/csrf")
    assert csrf.status_code == 200
    return str(csrf.json()["csrf_token"])


def test_pg_end_to_end_fastapi_tenant_isolation_and_notifications(tmp_path: Path) -> None:
    app_url, admin_url = get_postgres_urls()
    ensure_migrated_head(admin_url)
    reset_database_data(admin_url)
    settings = make_pg_settings(app_url, local_attachment_root=str(tmp_path / "pg_uploads"))

    with pg_engine_and_factory(app_url) as (_, factory):
        with factory() as db:
            org_a = create_organization(
                db,
                OrganizationCreateInput(
                    name="E2E Org A", slug="e2e-org-a", status=OrganizationStatus.ACTIVE
                ),
            )
            org_b = create_organization(
                db,
                OrganizationCreateInput(
                    name="E2E Org B", slug="e2e-org-b", status=OrganizationStatus.ACTIVE
                ),
            )
            cust_a = create_user(
                db,
                UserCreateInput(
                    email="e2e.cust.a@orga.example",
                    display_name="E2E Cust A",
                    account_type=AccountType.CUSTOMER,
                    status=AccountStatus.ACTIVE,
                ),
            )
            cust_b = create_user(
                db,
                UserCreateInput(
                    email="e2e.cust.b@orgb.example",
                    display_name="E2E Cust B",
                    account_type=AccountType.CUSTOMER,
                    status=AccountStatus.ACTIVE,
                ),
            )
            pse = create_user(
                db,
                UserCreateInput(
                    email="e2e.pse@nexttrace.io",
                    display_name="E2E PSE",
                    account_type=AccountType.INTERNAL,
                    status=AccountStatus.ACTIVE,
                ),
            )
            admin = create_user(
                db,
                UserCreateInput(
                    email="e2e.admin@nexttrace.io",
                    display_name="E2E Admin",
                    account_type=AccountType.INTERNAL,
                    status=AccountStatus.ACTIVE,
                ),
            )
            for u in (cust_a, cust_b, pse, admin):
                set_user_password(
                    db, user=u, plain_password="StrongPassword!123", settings=settings
                )

            set_postgres_tenant_context(db, organization_id=org_a.id, actor_user_id=cust_a.id)
            create_organization_membership(
                db,
                MembershipCreateInput(
                    organization_id=org_a.id,
                    user_id=cust_a.id,
                    role_key=RoleKey.CUSTOMER_USER,
                    status=MembershipStatus.ACTIVE,
                ),
            )
            set_postgres_tenant_context(db, organization_id=org_b.id, actor_user_id=cust_b.id)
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
                    user_id=pse.id, role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER
                ),
            )
            assign_global_internal_role(
                db,
                GlobalRoleAssignmentInput(user_id=admin.id, role_key=RoleKey.PLATFORM_ADMIN),
            )
            set_postgres_tenant_context(db, organization_id=org_a.id, actor_user_id=admin.id)
            grant = grant_internal_support_access(
                db,
                organization_id=org_a.id,
                target_user_id=pse.id,
                granted_by_user_id=admin.id,
                reason="E2E PG verification",
                expires_at=utc_now() + timedelta(hours=4),
            )
            db.commit()
            org_a_id, org_b_id = str(org_a.id), str(org_b.id)
            grant_id, admin_id = grant.id, admin.id

        app = create_app(settings)

        def _override_db() -> Generator[Session, None, None]:
            session = factory()
            try:
                yield session
                session.commit()
            except Exception:
                session.rollback()
                raise
            finally:
                bind_tenant_context(None)
                session.close()

        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_app_settings] = lambda: settings

        with TestClient(app) as client:
            # 1. Customer A creates ticket & uploads customer attachment
            csrf_a = _login_and_csrf(client, "e2e.cust.a@orga.example", "StrongPassword!123")
            tkt_res = client.post(
                f"/api/v1/organizations/{org_a_id}/tickets",
                headers={"X-CSRF-Token": csrf_a},
                json={
                    "title": "PG Integration Incident",
                    "product_service": "Gateway",
                    "category": "bug",
                    "impact": "high",
                    "description": "504 timeout on /auth/token",
                },
            )
            assert tkt_res.status_code == 201, tkt_res.text
            ticket_id = tkt_res.json()["id"]

            cust_up = client.post(
                f"/api/v1/organizations/{org_a_id}/tickets/{ticket_id}/attachments",
                headers={"X-CSRF-Token": csrf_a},
                files={"file": ("cust.log", b"timeout trace\n", "text/plain")},
            )
            assert cust_up.status_code == 201
            cust_att_id = cust_up.json()["id"]

            # 2. Customer B cannot read Customer A's ticket or attachment
            _login_and_csrf(client, "e2e.cust.b@orgb.example", "StrongPassword!123")
            assert (
                client.get(f"/api/v1/organizations/{org_a_id}/tickets/{ticket_id}").status_code
                == 403
            )
            assert (
                client.get(f"/api/v1/organizations/{org_b_id}/tickets/{ticket_id}").status_code
                == 404
            )
            assert (
                client.get(
                    f"/api/v1/organizations/{org_a_id}/tickets/{ticket_id}/attachments/{cust_att_id}/download"
                ).status_code
                == 403
            )

            # 3. Authorized PSE retrieves ticket, adds internal note, customer reply,
            # evidence, and internal evidence attachment
            csrf_pse = _login_and_csrf(client, "e2e.pse@nexttrace.io", "StrongPassword!123")
            assert (
                client.get(f"/api/v1/internal/tickets/{ticket_id}").status_code == 200
            )
            assert (
                client.post(
                    f"/api/v1/internal/tickets/{ticket_id}/messages",
                    headers={"X-CSRF-Token": csrf_pse},
                    json={
                        "visibility": TicketMessageVisibility.INTERNAL_NOTE.value,
                        "body": "INTERNAL_SECRET_DIAGNOSIS",
                    },
                ).status_code
                == 201
            )
            assert (
                client.post(
                    f"/api/v1/internal/tickets/{ticket_id}/messages",
                    headers={"X-CSRF-Token": csrf_pse},
                    json={
                        "visibility": TicketMessageVisibility.CUSTOMER_REPLY.value,
                        "body": "Customer-visible mitigation update.",
                    },
                ).status_code
                == 201
            )
            ev_res = client.post(
                f"/api/v1/internal/tickets/{ticket_id}/evidence",
                headers={"X-CSRF-Token": csrf_pse},
                json={
                    "title": "PG Heap Dump Summary",
                    "category": EvidenceCategory.LOG_EXCERPT.value,
                    "classification": EvidenceClassification.RELEVANT.value,
                    "description": "Internal heap pressure notes",
                    "content": "Heap usage 94% on worker-2",
                },
            )
            assert ev_res.status_code == 201
            evidence_id = ev_res.json()["id"]

            int_up = client.post(
                f"/api/v1/internal/tickets/{ticket_id}/evidence/{evidence_id}/attachments",
                headers={"X-CSRF-Token": csrf_pse},
                files={"file": ("internal.json", b'{"heap":"ok"}', "application/json")},
            )
            assert int_up.status_code == 201
            int_att_id = int_up.json()["id"]

            # 4. Run real PostgreSQL-backed NotificationOutboxWorker (owner/worker DB role)
            admin_engine = create_engine(admin_url, future=True)
            admin_factory = sessionmaker(
                bind=admin_engine, autoflush=False, autocommit=False, expire_on_commit=False
            )
            try:
                worker = NotificationOutboxWorker(admin_factory, settings=settings)
                stats = worker.run_once()
                assert stats["delivered"] >= 1
            finally:
                admin_engine.dispose()

            # 5. Customer A sees customer reply + customer attachment + notification,
            # never internal note, internal evidence, or internal attachment
            csrf_a = _login_and_csrf(client, "e2e.cust.a@orga.example", "StrongPassword!123")
            detail_a = client.get(
                f"/api/v1/organizations/{org_a_id}/tickets/{ticket_id}"
            ).json()
            replies_text = " ".join(r["body"] for r in detail_a["customer_replies"])
            assert "Customer-visible mitigation update." in replies_text
            assert "INTERNAL_SECRET_DIAGNOSIS" not in replies_text

            cust_atts = client.get(
                f"/api/v1/organizations/{org_a_id}/tickets/{ticket_id}/attachments"
            ).json()
            assert [a["id"] for a in cust_atts] == [cust_att_id]
            assert (
                client.get(
                    f"/api/v1/organizations/{org_a_id}/tickets/{ticket_id}/attachments/{int_att_id}/download"
                ).status_code
                == 404
            )

            notifs_a = client.get("/api/v1/notifications").json()["items"]
            assert len(notifs_a) >= 2
            event_types_a = {item["event_type"] for item in notifs_a}
            assert "ticket.created" in event_types_a
            assert "ticket.reply_received" in event_types_a
            notif_a_id = notifs_a[0]["id"]

            # 6. Customer B cannot read/mark Customer A's notification
            csrf_b = _login_and_csrf(client, "e2e.cust.b@orgb.example", "StrongPassword!123")
            assert (
                client.post(
                    f"/api/v1/notifications/{notif_a_id}/read",
                    headers={"X-CSRF-Token": csrf_b},
                ).status_code
                == 404
            )

            # 7. Revoking PSE's support grant immediately removes internal access
            with factory() as db:
                set_postgres_tenant_context(db, organization_id=org_a_id, actor_user_id=admin_id)
                revoke_internal_support_access(
                    db, grant_id=grant_id, revoked_by_user_id=admin_id
                )
                db.commit()

            _login_and_csrf(client, "e2e.pse@nexttrace.io", "StrongPassword!123")
            assert client.get(f"/api/v1/internal/tickets/{ticket_id}").status_code == 403
            assert client.get("/api/v1/internal/admin/summary").status_code == 403

            # 8. Platform Admin queries real PostgreSQL admin & operations endpoints
            _login_and_csrf(client, "e2e.admin@nexttrace.io", "StrongPassword!123")
            admin_summary = client.get("/api/v1/internal/admin/summary")
            assert admin_summary.status_code == 200
            assert admin_summary.json()["organization_count"] == 2
            assert admin_summary.json()["active_membership_count"] == 2
            assert client.get("/api/v1/internal/admin/organizations").status_code == 200
            assert client.get("/api/v1/internal/admin/users").status_code == 200
            grants_body = client.get("/api/v1/internal/admin/support-grants").json()
            assert grants_body["total"] == 1
            assert grants_body["items"][0]["status"] == "revoked"
            assert client.get("/api/v1/internal/operations/health").status_code == 200
