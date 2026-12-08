"""M14 Production Readiness, Operational Reliability & Hardening tests."""

from __future__ import annotations

import threading
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import app.models  # noqa: F401
import pytest
from app.api.dependencies import get_app_settings, get_db
from app.core.config import Settings
from app.main import create_app
from app.models.attachment import FileAttachment
from app.models.auth import AuthLoginAttempt, UserSession
from app.models.enums import (
    AccountStatus,
    AccountType,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
)
from app.models.operations import ApiRateLimitBucket, WorkerHeartbeat
from app.models.role import Role, UserGlobalRole
from app.models.ticket import Ticket
from app.schemas.identity import UserCreateInput
from app.schemas.membership import MembershipCreateInput
from app.schemas.organization import OrganizationCreateInput
from app.services.auth import hash_session_token, set_user_password
from app.services.identity import create_user
from app.services.membership import create_organization_membership
from app.services.organization import create_organization
from app.services.retention import purge_expired_operational_records
from app.services.role_catalog import seed_role_and_permission_catalog
from app.storage.local import LocalFilesystemStorageProvider
from app.storage.reconciliation import reconcile_local_storage_dry_run
from app.storage.s3 import S3CompatibleStorageProvider
from app.workers.notification_worker import NotificationOutboxWorker
from app.workers.notification_worker import main as notif_worker_main
from app.workers.sla_scheduler import SlaSchedulerWorker
from app.workers.sla_scheduler import main as sla_worker_main
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


def _make_sqlite_engine() -> tuple[Engine, sessionmaker[Session]]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn: object, _rec: object) -> None:
        cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base_tables = app.models  # noqa: F841
    from app.database.base import Base

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return engine, factory


def _test_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "_env_file": None,
        "app_env": "test",
        "cors_origins": "http://localhost:5173",
        "argon2_time_cost": 2,
        "argon2_memory_cost_kib": 19456,
        "argon2_parallelism": 1,
        "session_cookie_secure": False,
        "auth_csrf_secret": "m14-csrf-key-9xK2mP7qR4tV8wZ1bN5cD3fG6hJ0kL",
        "rate_limit_auth_requests": 3,
        "rate_limit_auth_window_seconds": 60,
        "rate_limit_ticket_create_requests": 2,
        "rate_limit_ticket_create_window_seconds": 60,
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def test_production_config_validation_rejects_insecure_defaults() -> None:
    valid_prod = {
        "_env_file": None,
        "app_env": "production",
        "database_url": "postgresql+psycopg://app:StrongPass!1@db.internal:5432/nexttrace",
        "cors_origins": "https://app.nexttrace.example",
        "session_cookie_secure": True,
        "auth_csrf_secret": "9xK2mP7qR4tV8wZ1bN5cD3fG6hJ0kL9p",
    }
    cfg = Settings(**valid_prod)  # type: ignore[arg-type]
    summary = cfg.safe_diagnostics_summary()
    assert summary["app_env"] == "production"
    assert summary["csrf_secret_configured"] is True
    assert "StrongPass" not in str(summary)
    assert "9xK2mP7q" not in str(summary)

    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(**{**valid_prod, "database_url": None})  # type: ignore[arg-type]

    with pytest.raises(ValidationError, match="https://"):
        Settings(**{**valid_prod, "cors_origins": "http://app.nexttrace.example"})  # type: ignore[arg-type]

    with pytest.raises(ValidationError, match="Localhost"):
        Settings(**{**valid_prod, "cors_origins": "https://localhost:5173"})  # type: ignore[arg-type]

    with pytest.raises(ValidationError, match="Wildcard"):
        Settings(**{**valid_prod, "cors_origins": "*"})  # type: ignore[arg-type]

    with pytest.raises(ValidationError, match="SESSION_COOKIE_SECURE"):
        Settings(**{**valid_prod, "session_cookie_secure": False})  # type: ignore[arg-type]

    with pytest.raises(ValidationError, match="high-entropy"):
        Settings(
            **{  # type: ignore[arg-type]
                **valid_prod,
                "auth_csrf_secret": "placeholder-secret-at-least-32-chars",
            }
        )

    with pytest.raises(ValidationError, match="local_dev"):
        Settings(**{**valid_prod, "notification_email_provider": "local_dev"})  # type: ignore[arg-type]

    with pytest.raises(ValidationError, match="ATTACHMENT_S3_USE_IAM_ROLE"):
        Settings(
            **{  # type: ignore[arg-type]
                **valid_prod,
                "attachment_storage_provider": "s3",
                "attachment_s3_bucket": "bkt",
            }
        )


def test_security_headers_hsts_and_request_body_size_limit(tmp_path: Path) -> None:
    prod_settings = _test_settings(
        app_env="staging",
        database_url="postgresql+psycopg://u:p@localhost:5432/db",
        cors_origins="https://staging.nexttrace.example",
        session_cookie_secure=True,
        trust_proxy_headers=True,
        max_request_body_bytes=1024,
        attachment_max_size_bytes=1024,
        attachment_local_root=str(tmp_path / "att"),
    )
    app = create_app(prod_settings)
    with TestClient(app) as client:
        # Local HTTP (without HTTPS) must not emit HSTS
        http_res = client.get("/api/v1/health")
        assert http_res.status_code == 200
        assert "Strict-Transport-Security" not in http_res.headers
        assert http_res.headers["X-Content-Type-Options"] == "nosniff"
        assert http_res.headers["X-Frame-Options"] == "DENY"
        assert "Content-Security-Policy" in http_res.headers
        assert "Permissions-Policy" in http_res.headers

        # HTTPS behind trusted proxy emits HSTS
        https_res = client.get("/api/v1/health", headers={"X-Forwarded-Proto": "https"})
        assert https_res.status_code == 200
        assert "max-age=" in https_res.headers["Strict-Transport-Security"]

        # Oversized Content-Length rejected with 413 and correlation envelope
        oversized = client.post(
            "/api/v1/auth/login",
            headers={"Content-Length": "4096", "Content-Type": "application/json"},
            content=b"{}",
        )
        assert oversized.status_code == 413
        assert oversized.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
        assert oversized.headers.get("X-Correlation-ID")


def test_operational_health_access_control_and_rate_limiting(tmp_path: Path) -> None:
    engine, factory = _make_sqlite_engine()
    settings = _test_settings(attachment_local_root=str(tmp_path / "att"))
    app = create_app(settings)

    def _override_db() -> Generator[Session, None, None]:
        with factory() as s:
            yield s

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: settings

    try:
        with factory() as s:
            seed_role_and_permission_catalog(s)
            org = create_organization(
                s,
                OrganizationCreateInput(
                    name="Ops Org", slug="ops-org", status=OrganizationStatus.ACTIVE
                ),
            )
            admin = create_user(
                s,
                UserCreateInput(
                    email="ops.admin@nexttrace.io",
                    display_name="Ops Admin",
                    account_type=AccountType.INTERNAL,
                    status=AccountStatus.ACTIVE,
                ),
            )
            admin_role = s.scalar(
                select(Role).where(Role.key == RoleKey.PLATFORM_ADMIN.value)
            )
            assert admin_role is not None
            s.add(UserGlobalRole(user_id=admin.id, role_id=admin_role.id))
            set_user_password(
                s, user=admin, plain_password="StrongPassword!123", settings=settings
            )

            cust = create_user(
                s,
                UserCreateInput(
                    email="ops.cust@org.example",
                    display_name="Ops Cust",
                    account_type=AccountType.CUSTOMER,
                    status=AccountStatus.ACTIVE,
                ),
            )
            set_user_password(
                s, user=cust, plain_password="StrongPassword!123", settings=settings
            )
            create_organization_membership(
                s,
                MembershipCreateInput(
                    organization_id=org.id,
                    user_id=cust.id,
                    role_key=RoleKey.CUSTOMER_USER,
                    status=MembershipStatus.ACTIVE,
                ),
            )
            s.commit()
            org_id = org.id

        with TestClient(app) as client:
            # Unauthenticated -> 401
            assert client.get("/api/v1/internal/operations/health").status_code == 401

            # Customer login & denial on /internal/operations/health -> 403
            login_cust = client.post(
                "/api/v1/auth/login",
                json={"email": "ops.cust@org.example", "password": "StrongPassword!123"},
            )
            assert login_cust.status_code == 200
            assert "no-store" in login_cust.headers.get("Cache-Control", "")
            assert client.get("/api/v1/internal/operations/health").status_code == 403

            # Ticket creation rate limit (limit=2): 3rd request -> 429 + Retry-After
            csrf_cust = client.get("/api/v1/auth/csrf").json()["csrf_token"]
            for idx in range(2):
                res = client.post(
                    f"/api/v1/organizations/{org_id}/tickets",
                    headers={"X-CSRF-Token": csrf_cust},
                    json={
                        "title": f"Rate test {idx}",
                        "description": "Detailed description for rate limit test",
                        "product_service": "API",
                        "category": "bug",
                        "impact": "low",
                    },
                )
                assert res.status_code == 201
            limited = client.post(
                f"/api/v1/organizations/{org_id}/tickets",
                headers={"X-CSRF-Token": csrf_cust},
                json={
                    "title": "Rate test 3",
                    "description": "Detailed description for rate limit test",
                    "product_service": "API",
                    "category": "bug",
                    "impact": "low",
                },
            )
            assert limited.status_code == 429
            assert int(limited.headers["Retry-After"]) >= 1

            # Spoofed X-Forwarded-For does not bypass IP rate limit when trust_proxy_headers=False
            client.cookies.clear()
            for idx in range(3):
                r = client.post(
                    "/api/v1/auth/login",
                    headers={"X-Forwarded-For": f"10.0.0.{idx + 1}"},
                    json={"email": "nobody@example.com", "password": "WrongPassword!123"},
                )
                assert r.status_code in {200, 401, 429}
            blocked_login = client.post(
                "/api/v1/auth/login",
                headers={"X-Forwarded-For": "10.0.0.99"},
                json={"email": "nobody@example.com", "password": "WrongPassword!123"},
            )
            assert blocked_login.status_code == 429
            assert int(blocked_login.headers["Retry-After"]) >= 1

        # Fresh app/client for Platform Admin diagnostics check
        admin_settings = _test_settings(
            attachment_local_root=str(tmp_path / "att"), rate_limit_enabled=False
        )
        app2 = create_app(admin_settings)
        app2.dependency_overrides[get_db] = _override_db
        app2.dependency_overrides[get_app_settings] = lambda: admin_settings
        with TestClient(app2) as admin_client:
            admin_login = admin_client.post(
                "/api/v1/auth/login",
                json={"email": "ops.admin@nexttrace.io", "password": "StrongPassword!123"},
            )
            assert admin_login.status_code == 200
            ops = admin_client.get("/api/v1/internal/operations/health")
            assert ops.status_code == 200
            body = ops.json()
            assert body["storage"]["provider"] == "local"
            assert body["storage"]["status"] == "ok"
            assert "notifications_queue" in body
            assert "sla_scheduler" in body
            assert body["config_posture"]["csrf_secret_configured"] is True
    finally:
        engine.dispose()


def test_worker_lifecycle_heartbeats_transient_recovery_and_exit_codes() -> None:
    engine, factory = _make_sqlite_engine()
    settings = _test_settings()
    try:
        # Fatal startup without DATABASE_URL returns non-zero exit code 2
        with patch("app.workers.notification_worker.get_settings", return_value=settings):
            with patch("app.workers.notification_worker.get_session_factory", return_value=None):
                assert notif_worker_main(["--once"]) == 2
        with patch("app.workers.sla_scheduler.get_settings", return_value=settings):
            with patch("app.workers.sla_scheduler.get_session_factory", return_value=None):
                assert sla_worker_main(["--once"]) == 2

        notif_worker = NotificationOutboxWorker(factory, settings=settings, poll_interval_seconds=1)
        assert notif_worker.run_forever(max_cycles=1) == 0

        sla_worker = SlaSchedulerWorker(factory, settings=settings, poll_interval_seconds=1)
        assert sla_worker.run_forever(max_cycles=1) == 0

        with factory() as s:
            rows = {r.worker_name: r for r in s.scalars(select(WorkerHeartbeat)).all()}
            assert "notification_worker" in rows
            assert "sla_scheduler" in rows
            assert rows["notification_worker"].status == "stopped"
            assert rows["notification_worker"].last_success_at is not None
            assert rows["sla_scheduler"].status == "stopped"
            assert rows["sla_scheduler"].last_success_at is not None

        # Transient DB error is classified safely and worker loop survives
        with patch(
            "app.workers.sla_scheduler.evaluate_sla_and_escalations_batch",
            side_effect=OperationalError("SELECT 1", None, Exception("conn lost")),
        ):
            assert sla_worker.run_forever(max_cycles=1) == 0

        with factory() as s:
            row = s.get(WorkerHeartbeat, "sla_scheduler")
            assert row is not None
            assert row.last_failure_at is not None
            assert row.last_error_code == "database_transient"
            assert row.consecutive_failures >= 1

        # Non-overlapping lock skips concurrent execution in same process
        started = threading.Event()
        release = threading.Event()

        def _slow_cycle() -> dict[str, int]:
            started.set()
            release.wait(timeout=2)
            return {"processed": 1}

        t = threading.Thread(target=lambda: sla_worker._runner.execute_non_overlapping(_slow_cycle))
        t.start()
        assert started.wait(timeout=1)
        overlap_result = sla_worker._runner.execute_non_overlapping(_slow_cycle)
        assert overlap_result == {"skipped_overlap": 1}
        release.set()
        t.join(timeout=2)
    finally:
        engine.dispose()


def test_storage_reconciliation_dry_run_and_retention(tmp_path: Path) -> None:
    engine, factory = _make_sqlite_engine()
    storage = LocalFilesystemStorageProvider(tmp_path / "attachments")
    try:
        assert storage.check_availability() == (True, "ok")
        assert S3CompatibleStorageProvider(bucket=None, client=None).check_availability() == (
            False,
            "not_configured",
        )

        with factory() as s:
            org = create_organization(
                s,
                OrganizationCreateInput(
                    name="Recon Org", slug="recon-org", status=OrganizationStatus.ACTIVE
                ),
            )
            user = create_user(
                s,
                UserCreateInput(
                    email="recon@org.example",
                    display_name="Recon User",
                    account_type=AccountType.CUSTOMER,
                    status=AccountStatus.ACTIVE,
                ),
            )
            ticket = Ticket(
                organization_id=org.id,
                reference="NT-RECON-1",
                title="Recon",
                description="Body",
                product_service="API",
                category="bug",
                impact="low",
                status="open",
                priority="low",
                created_by_user_id=user.id,
            )
            s.add(ticket)
            s.flush()

            valid_meta = storage.store_stream(
                object_key="valid/file.txt",
                chunks=iter([b"hello world"]),
                max_bytes=1024,
                content_type="text/plain",
            )
            s.add(
                FileAttachment(
                    organization_id=org.id,
                    ticket_id=ticket.id,
                    visibility="customer_visible",
                    display_filename="file.txt",
                    object_key=valid_meta.object_key,
                    content_type="text/plain",
                    size_bytes=valid_meta.size_bytes,
                    sha256_checksum=valid_meta.sha256_checksum,
                    uploaded_by_user_id=user.id,
                    storage_provider="local",
                )
            )
            s.add(
                FileAttachment(
                    organization_id=org.id,
                    ticket_id=ticket.id,
                    visibility="customer_visible",
                    display_filename="missing.txt",
                    object_key="missing/gone.txt",
                    content_type="text/plain",
                    size_bytes=10,
                    sha256_checksum="0" * 64,
                    uploaded_by_user_id=user.id,
                    storage_provider="local",
                )
            )
            storage.store_stream(
                object_key="orphan/extra.txt",
                chunks=iter([b"orphan bytes"]),
                max_bytes=1024,
                content_type="text/plain",
            )

            # Seed expired operational records for retention check
            old_ts = datetime.now(UTC) - timedelta(days=45)
            s.add(
                UserSession(
                    user_id=user.id,
                    token_hash=hash_session_token("expired-token-1"),
                    csrf_nonce="nonce",
                    idle_expires_at=old_ts,
                    absolute_expires_at=old_ts,
                    last_seen_at=old_ts,
                )
            )
            s.add(
                AuthLoginAttempt(
                    bucket_key="ip:expired",
                    scope="ip",
                    failed_count=1,
                    window_started_at=old_ts,
                    expires_at=old_ts,
                )
            )
            s.add(
                ApiRateLimitBucket(
                    bucket_key="ip:test:old",
                    scope="ip",
                    route_group="auth_login",
                    window_started_at=old_ts,
                    window_seconds=60,
                    request_count=1,
                )
            )
            s.commit()

            report = reconcile_local_storage_dry_run(s, storage, verify_checksums=True)
            assert report.dry_run is True
            assert report.missing_objects == ["missing/gone.txt"]
            assert report.orphaned_objects == ["orphan/extra.txt"]
            assert report.checksum_mismatches == []
            assert not report.is_clean
            # Orphaned file is NOT deleted by dry-run
            assert (tmp_path / "attachments" / "objects" / "orphan" / "extra.txt").exists()

            dry_ret = purge_expired_operational_records(s, retention_days=30, dry_run=True)
            assert dry_ret.expired_sessions_count == 1
            assert dry_ret.expired_login_buckets_count == 1
            assert dry_ret.expired_rate_limit_buckets_count == 1

            exec_ret = purge_expired_operational_records(s, retention_days=30, dry_run=False)
            assert exec_ret.expired_sessions_count == 1
            # Tickets and attachments remain untouched
            assert s.get(Ticket, ticket.id) is not None
    finally:
        engine.dispose()
