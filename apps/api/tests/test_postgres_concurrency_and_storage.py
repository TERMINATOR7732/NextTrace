"""Live PostgreSQL connection-pool safety, worker concurrency, and M11 storage integration tests."""

from __future__ import annotations

import io
import threading
import uuid
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import app.models  # noqa: F401
import pytest
from app.models.attachment import FileAttachment
from app.models.enums import (
    AccountStatus,
    AccountType,
    EscalationTargetType,
    MembershipStatus,
    NotificationEventType,
    OrganizationStatus,
    OutboxDeliveryState,
    RoleKey,
    SlaMetric,
)
from app.models.mixins import utc_now
from app.models.notification import Notification, NotificationOutbox
from app.models.sla import (
    BusinessCalendar,
    EscalationLevel,
    EscalationPolicy,
    SlaPolicy,
    TicketEscalation,
)
from app.models.ticket import Ticket
from app.notifications.outbox import (
    claim_outbox_batch,
    enqueue_notifications,
    process_outbox_batch,
    process_outbox_item,
)
from app.schemas.identity import UserCreateInput
from app.schemas.membership import MembershipCreateInput
from app.schemas.organization import OrganizationCreateInput
from app.services.attachment import delete_internal_attachment, upload_customer_ticket_attachment
from app.services.identity import create_user
from app.services.membership import create_organization_membership
from app.services.organization import create_organization
from app.services.sla_engine import apply_sla_to_ticket, evaluate_sla_and_escalations_batch
from app.storage.local import LocalFilesystemStorageProvider
from app.tenancy.context import (
    bind_tenant_context,
    get_current_tenant_context,
    set_postgres_tenant_context,
)
from app.tenancy.models import TenantAccessKind, TenantContext
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from tests.postgres_helpers import (
    ensure_migrated_head,
    get_postgres_urls,
    make_pg_settings,
    pg_engine_and_factory,
    reset_database_data,
)

pytestmark = [pytest.mark.integration, pytest.mark.postgres]


def test_pg_connection_pool_isolation_and_context_cleanup() -> None:
    app_url, admin_url = get_postgres_urls()
    ensure_migrated_head(admin_url)
    reset_database_data(admin_url)

    # Single-connection pool guarantees same backend PID is reused across checkouts.
    with pg_engine_and_factory(app_url, pool_size=1, max_overflow=0) as (_, factory):
        with factory() as s:
            org_a = create_organization(
                s,
                OrganizationCreateInput(
                    name="Pool Org A", slug="pool-org-a", status=OrganizationStatus.ACTIVE
                ),
            )
            user_a = create_user(
                s,
                UserCreateInput(
                    email="pool.a@example.com",
                    display_name="Pool User A",
                    account_type=AccountType.CUSTOMER,
                    status=AccountStatus.ACTIVE,
                ),
            )
            s.commit()
            org_a_id, user_a_id = org_a.id, user_a.id

        # 1. Transaction-local context is cleared after commit on the same pooled PID
        with factory() as s1:
            pid1 = s1.execute(text("SELECT pg_backend_pid()")).scalar_one()
            set_postgres_tenant_context(s1, organization_id=org_a_id, actor_user_id=user_a_id)
            s1.execute(
                text(
                    "INSERT INTO tickets (id, organization_id, reference, title, description, "
                    "product_service, category, impact, status, priority, created_by_user_id, "
                    "created_at, updated_at) "
                    "VALUES (:id, :oid, 'NT-POOL', 'Pool Ticket', 'Desc', 'API', 'bug', "
                    "'high', 'new', 'high', :uid, NOW(), NOW())"
                ),
                {"id": uuid.uuid4(), "oid": org_a_id, "uid": user_a_id},
            )
            s1.commit()

        with factory() as s2:
            pid2 = s2.execute(text("SELECT pg_backend_pid()")).scalar_one()
            assert pid1 == pid2
            org_guc = s2.execute(
                text("SELECT current_setting('app.current_organization_id', true)")
            ).scalar_one()
            assert org_guc in (None, "")
            assert s2.execute(text("SELECT id FROM tickets")).fetchall() == []

        # 2. Failed transaction / rollback clears context on the same pooled PID
        try:
            with factory() as s3:
                set_postgres_tenant_context(s3, organization_id=org_a_id, actor_user_id=user_a_id)
                bind_tenant_context(
                    TenantContext(
                        actor_user_id=user_a_id,
                        actor_account_type=AccountType.CUSTOMER,
                        organization_id=org_a_id,
                        access_kind=TenantAccessKind.CUSTOMER_MEMBERSHIP,
                        membership_id=uuid.uuid4(),
                        effective_role_key=RoleKey.CUSTOMER_USER,
                        permissions=frozenset(),
                    )
                )
                raise RuntimeError("Simulated handler failure")
        except RuntimeError:
            bind_tenant_context(None)

        with factory() as s4:
            pid4 = s4.execute(text("SELECT pg_backend_pid()")).scalar_one()
            assert pid4 == pid1
            assert get_current_tenant_context() is None
            org_guc4 = s4.execute(
                text("SELECT current_setting('app.current_organization_id', true)")
            ).scalar_one()
            assert org_guc4 in (None, "")
            assert s4.execute(text("SELECT id FROM tickets")).fetchall() == []


def test_pg_outbox_for_update_skip_locked_and_lease_recovery() -> None:
    app_url, admin_url = get_postgres_urls()
    ensure_migrated_head(admin_url)
    reset_database_data(admin_url)
    settings = make_pg_settings(app_url)

    with pg_engine_and_factory(app_url, pool_size=4, max_overflow=2) as (_, factory):
        with factory() as s:
            org = create_organization(
                s,
                OrganizationCreateInput(
                    name="Outbox Org", slug="outbox-org", status=OrganizationStatus.ACTIVE
                ),
            )
            user = create_user(
                s,
                UserCreateInput(
                    email="outbox.cust@example.com",
                    display_name="Outbox Cust",
                    account_type=AccountType.CUSTOMER,
                    status=AccountStatus.ACTIVE,
                ),
            )
            set_postgres_tenant_context(s, organization_id=org.id, actor_user_id=user.id)
            create_organization_membership(
                s,
                MembershipCreateInput(
                    organization_id=org.id,
                    user_id=user.id,
                    role_key=RoleKey.CUSTOMER_USER,
                    status=MembershipStatus.ACTIVE,
                ),
            )
            set_postgres_tenant_context(s, organization_id=org.id, actor_user_id=user.id)
            c1 = enqueue_notifications(
                s,
                event_type=NotificationEventType.TICKET_CREATED,
                recipients=[user],
                organization_id=org.id,
                resource_type="ticket",
                resource_id=uuid.uuid4(),
                dedup_key="pg-skip-1",
                template_vars={"reference": "NT-SKIP1"},
                settings=settings,
            )
            c2 = enqueue_notifications(
                s,
                event_type=NotificationEventType.TICKET_CREATED,
                recipients=[user],
                organization_id=org.id,
                resource_type="ticket",
                resource_id=uuid.uuid4(),
                dedup_key="pg-skip-2",
                template_vars={"reference": "NT-SKIP2"},
                settings=settings,
            )
            assert c1 == 1 and c2 == 1
            s.commit()
            org_id, user_id = org.id, user.id

    # Two concurrent workers use separate PostgreSQL connections (`admin_url` or `app_url`
    # with context). Worker 1 locks row 1; Worker 2 skips locked row 1 and claims row 2.
    admin_engine = create_engine(admin_url, pool_size=4, future=True)
    admin_factory = sessionmaker(
        bind=admin_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    w1_claimed_event = threading.Event()
    w2_done_event = threading.Event()
    claimed_by_w1: list[uuid.UUID] = []
    claimed_by_w2: list[uuid.UUID] = []
    errors: list[BaseException] = []

    def worker1() -> None:
        try:
            with admin_factory() as s1:
                set_postgres_tenant_context(s1, organization_id=org_id, actor_user_id=user_id)
                items = claim_outbox_batch(s1, worker_id="pg-w1", batch_size=1)
                claimed_by_w1.extend(i.id for i in items)
                w1_claimed_event.set()
                assert w2_done_event.wait(timeout=10)
                for item in items:
                    process_outbox_item(s1, item=item, settings=settings)
                s1.commit()
        except BaseException as exc:
            errors.append(exc)
            w1_claimed_event.set()

    def worker2() -> None:
        try:
            assert w1_claimed_event.wait(timeout=10)
            with admin_factory() as s2:
                set_postgres_tenant_context(s2, organization_id=org_id, actor_user_id=user_id)
                items = claim_outbox_batch(s2, worker_id="pg-w2", batch_size=2)
                claimed_by_w2.extend(i.id for i in items)
                for item in items:
                    process_outbox_item(s2, item=item, settings=settings)
                s2.commit()
        except BaseException as exc:
            errors.append(exc)
        finally:
            w2_done_event.set()

    try:
        t1 = threading.Thread(target=worker1)
        t2 = threading.Thread(target=worker2)
        t1.start()
        t2.start()
        t1.join(timeout=15)
        t2.join(timeout=15)

        assert errors == []
        assert len(claimed_by_w1) == 1
        assert len(claimed_by_w2) == 1
        assert claimed_by_w1[0] != claimed_by_w2[0]

        with admin_factory() as s:
            set_postgres_tenant_context(s, organization_id=org_id, actor_user_id=user_id)
            notifs = list(s.scalars(select(Notification)).all())
            assert len(notifs) == 2

            # Simulate expired processing lease and verify recovery
            outbox = s.scalar(select(NotificationOutbox).limit(1))
            assert outbox is not None
            outbox.delivery_state = OutboxDeliveryState.PROCESSING.value
            outbox.lease_owner = "crashed-pg-worker"
            outbox.lease_expires_at = utc_now() - timedelta(minutes=2)
            s.commit()

            set_postgres_tenant_context(s, organization_id=org_id, actor_user_id=user_id)
            rec = process_outbox_batch(s, settings=settings, worker_id="pg-recovery")
            assert rec["claimed"] == 1
            assert rec["delivered"] == 1
    finally:
        admin_engine.dispose()


def test_pg_sla_scheduler_concurrent_escalation_idempotency() -> None:
    app_url, admin_url = get_postgres_urls()
    ensure_migrated_head(admin_url)
    reset_database_data(admin_url)

    admin_engine = create_engine(admin_url, pool_size=4, future=True)
    admin_factory = sessionmaker(
        bind=admin_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    try:
        with admin_factory() as s:
            org = create_organization(
                s,
                OrganizationCreateInput(
                    name="SLA Concurrency Org",
                    slug="sla-conc-org",
                    status=OrganizationStatus.ACTIVE,
                ),
            )
            cust = create_user(
                s,
                UserCreateInput(
                    email="sla.cust@example.com",
                    display_name="SLA Cust",
                    account_type=AccountType.CUSTOMER,
                    status=AccountStatus.ACTIVE,
                ),
            )
            set_postgres_tenant_context(s, organization_id=org.id, actor_user_id=cust.id)
            cal = BusinessCalendar(
                organization_id=org.id,
                name="24x7",
                timezone="UTC",
                working_days_json=[0, 1, 2, 3, 4, 5, 6],
                working_intervals_json=[{"start": "00:00", "end": "23:59"}],
                holidays_json=[],
                exceptional_working_days_json={},
                is_active=True,
            )
            s.add(cal)
            s.flush()
            esc_pol = EscalationPolicy(organization_id=org.id, name="Esc Policy", is_active=True)
            s.add(esc_pol)
            s.flush()
            s.add(
                EscalationLevel(
                    organization_id=org.id,
                    escalation_policy_id=esc_pol.id,
                    level_order=1,
                    sla_metric=SlaMetric.FIRST_RESPONSE.value,
                    trigger_offset_minutes=0,
                    target_type=EscalationTargetType.SUPPORT_MANAGER.value,
                    is_active=True,
                )
            )
            sla_pol = SlaPolicy(
                organization_id=org.id,
                name="Urgent",
                priorities_json=["high"],
                first_response_target_minutes=15,
                resolution_target_minutes=60,
                business_calendar_id=cal.id,
                escalation_policy_id=esc_pol.id,
            )
            s.add(sla_pol)
            s.flush()
            tkt = Ticket(
                organization_id=org.id,
                reference="NT-SLAC",
                title="Overdue SLA",
                description="Details",
                product_service="API",
                category="bug",
                impact="high",
                status="open",
                priority="high",
                created_by_user_id=cust.id,
            )
            s.add(tkt)
            s.flush()
            inst = apply_sla_to_ticket(s, ticket=tkt, actor_user_id=cust.id)
            assert inst is not None
            inst.first_response_deadline_at = utc_now() - timedelta(minutes=10)
            s.commit()
            org_id, cust_id = org.id, cust.id

        barrier = threading.Barrier(2)
        results: list[dict[str, int]] = []
        errors: list[BaseException] = []

        def run_scheduler() -> None:
            try:
                barrier.wait(timeout=10)
                with admin_factory() as sx:
                    set_postgres_tenant_context(sx, organization_id=org_id, actor_user_id=cust_id)
                    results.append(evaluate_sla_and_escalations_batch(sx, organization_id=org_id))
            except BaseException as exc:
                errors.append(exc)

        t1 = threading.Thread(target=run_scheduler)
        t2 = threading.Thread(target=run_scheduler)
        t1.start()
        t2.start()
        t1.join(timeout=15)
        t2.join(timeout=15)

        assert errors == []
        assert len(results) == 2
        with admin_factory() as s:
            set_postgres_tenant_context(s, organization_id=org_id, actor_user_id=cust_id)
            escalations = list(s.scalars(select(TicketEscalation)).all())
            assert len(escalations) == 1
    finally:
        admin_engine.dispose()


def test_pg_attachment_storage_commit_compensation_and_delete(tmp_path: Path) -> None:
    app_url, admin_url = get_postgres_urls()
    ensure_migrated_head(admin_url)
    reset_database_data(admin_url)
    settings = make_pg_settings(app_url, local_attachment_root=str(tmp_path / "attachments"))
    storage = LocalFilesystemStorageProvider(root_dir=tmp_path / "attachments")

    with pg_engine_and_factory(app_url) as (_, factory):
        with factory() as s:
            org = create_organization(
                s,
                OrganizationCreateInput(
                    name="Attach PG Org", slug="attach-pg-org", status=OrganizationStatus.ACTIVE
                ),
            )
            cust = create_user(
                s,
                UserCreateInput(
                    email="attach.pg@example.com",
                    display_name="Attach Cust",
                    account_type=AccountType.CUSTOMER,
                    status=AccountStatus.ACTIVE,
                ),
            )
            pse = create_user(
                s,
                UserCreateInput(
                    email="attach.pse@nexttrace.io",
                    display_name="Attach PSE",
                    account_type=AccountType.INTERNAL,
                    status=AccountStatus.ACTIVE,
                ),
            )
            set_postgres_tenant_context(s, organization_id=org.id, actor_user_id=cust.id)
            tkt = Ticket(
                organization_id=org.id,
                reference="NT-ATTPG",
                title="Attachment PG",
                description="Details",
                product_service="API",
                category="bug",
                impact="high",
                status="open",
                priority="high",
                created_by_user_id=cust.id,
            )
            s.add(tkt)
            s.commit()
            org_id, cust_id, pse_id, ticket_id = org.id, cust.id, pse.id, tkt.id

        cust_ctx = TenantContext(
            organization_id=org_id,
            actor_user_id=cust_id,
            actor_account_type=AccountType.CUSTOMER,
            access_kind=TenantAccessKind.CUSTOMER_MEMBERSHIP,
            effective_role_key=RoleKey.CUSTOMER_USER,
            permissions=frozenset({"customer.tickets.create", "customer.tickets.read"}),
            membership_id=uuid.uuid4(),
        )
        pse_ctx = TenantContext(
            organization_id=org_id,
            actor_user_id=pse_id,
            actor_account_type=AccountType.INTERNAL,
            access_kind=TenantAccessKind.INTERNAL_SUPPORT_GRANT,
            effective_role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
            permissions=frozenset({"support.tickets.manage", "support.internal_notes.read"}),
            support_grant_id=uuid.uuid4(),
        )

        # 1. Valid upload commits DB row and persists file on disk
        with factory() as s:
            set_postgres_tenant_context(s, organization_id=org_id, actor_user_id=cust_id)
            att = upload_customer_ticket_attachment(
                s,
                tenant_context=cust_ctx,
                ticket_id=ticket_id,
                raw_filename="pg-trace.log",
                declared_content_type="text/plain",
                file_obj=io.BytesIO(b"2026-12-07T12:00:00Z OK\n"),
                settings=settings,
                storage=storage,
            )
            s.commit()
            set_postgres_tenant_context(s, organization_id=org_id, actor_user_id=cust_id)
            db_att = s.get(FileAttachment, att.id)
            assert db_att is not None
            obj_file = (tmp_path / "attachments" / "objects" / db_att.object_key).resolve()
            assert obj_file.exists()
            att_id = att.id

        # 2. Simulated DB flush failure compensates by deleting the newly written object
        with factory() as s:
            set_postgres_tenant_context(s, organization_id=org_id, actor_user_id=cust_id)
            with (
                patch.object(
                    Session,
                    "flush",
                    side_effect=OperationalError("DB flush failed", None, Exception("boom")),
                ),
                pytest.raises(OperationalError),
            ):
                upload_customer_ticket_attachment(
                    s,
                    tenant_context=cust_ctx,
                    ticket_id=ticket_id,
                    raw_filename="orphan-check.log",
                    declared_content_type="text/plain",
                    file_obj=io.BytesIO(b"should be cleaned up\n"),
                    settings=settings,
                    storage=storage,
                )
            # Only the first attachment's file remains on disk (zero orphans)
            all_files = [p for p in (tmp_path / "attachments").rglob("*") if p.is_file()]
            assert len(all_files) == 1

        # 3. Internal delete marks deleted_at and deletes object from storage
        with factory() as s:
            set_postgres_tenant_context(s, organization_id=org_id, actor_user_id=pse_id)
            tkt_ref = s.get(Ticket, ticket_id)
            assert tkt_ref is not None
            delete_internal_attachment(
                s,
                tenant_context=pse_ctx,
                ticket=tkt_ref,
                attachment_id=att_id,
                storage=storage,
            )
            s.commit()
            set_postgres_tenant_context(s, organization_id=org_id, actor_user_id=pse_id)
            row = s.get(FileAttachment, att_id)
            assert row is not None and row.deleted_at is not None
            assert not obj_file.exists()


def test_pg_m14_worker_heartbeats_and_rate_limiting() -> None:
    from app.models.operations import WorkerHeartbeat
    from app.security.rate_limit import enforce_rate_limit
    from app.workers.notification_worker import NotificationOutboxWorker
    from app.workers.sla_scheduler import SlaSchedulerWorker
    from fastapi import HTTPException

    app_url, admin_url = get_postgres_urls()
    ensure_migrated_head(admin_url)
    reset_database_data(admin_url)

    settings = make_pg_settings(app_url)
    admin_engine = create_engine(admin_url, future=True)
    admin_factory = sessionmaker(
        bind=admin_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    try:
        notif_worker = NotificationOutboxWorker(
            admin_factory, settings=settings, poll_interval_seconds=1
        )
        sla_worker = SlaSchedulerWorker(admin_factory, settings=settings, poll_interval_seconds=1)
        assert notif_worker.run_forever(max_cycles=1) == 0
        assert sla_worker.run_forever(max_cycles=1) == 0

        with pg_engine_and_factory(app_url) as (_, app_factory):
            with app_factory() as s:
                hbs = {r.worker_name: r for r in s.scalars(select(WorkerHeartbeat)).all()}
                assert hbs["notification_worker"].status == "stopped"
                assert hbs["notification_worker"].last_success_at is not None
                assert hbs["sla_scheduler"].status == "stopped"
                assert hbs["sla_scheduler"].last_success_at is not None

                # PostgreSQL FOR UPDATE rate-limit bucket enforcement
                enforce_rate_limit(
                    s,
                    scope="ip",
                    route_group="pg_test",
                    identifier="198.51.100.10",
                    limit=2,
                    window_seconds=60,
                )
                enforce_rate_limit(
                    s,
                    scope="ip",
                    route_group="pg_test",
                    identifier="198.51.100.10",
                    limit=2,
                    window_seconds=60,
                )
                with pytest.raises(HTTPException) as exc_info:
                    enforce_rate_limit(
                        s,
                        scope="ip",
                        route_group="pg_test",
                        identifier="198.51.100.10",
                        limit=2,
                        window_seconds=60,
                    )
                assert exc_info.value.status_code == 429
                assert int((exc_info.value.headers or {})["Retry-After"]) >= 1
    finally:
        admin_engine.dispose()
