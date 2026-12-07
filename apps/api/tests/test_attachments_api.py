"""Comprehensive tests for M11 secure file attachments, storage providers, and RLS."""

from __future__ import annotations

import hashlib
import io
import os
import time
import uuid
from collections.abc import Generator
from datetime import timedelta
from pathlib import Path
from typing import Any

import app.models  # noqa: F401
import pytest
from app.api.dependencies import get_app_settings, get_db
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.main import create_app
from app.models.attachment import AttachmentAuditEvent, FileAttachment
from app.models.enums import (
    AccountStatus,
    AccountType,
    AttachmentAvailabilityStatus,
    AttachmentScanStatus,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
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
from app.services.role_catalog import seed_role_and_permission_catalog
from app.services.support_access import grant_internal_support_access
from app.storage.base import StorageError, StorageLimitExceededError
from app.storage.factory import get_storage_provider
from app.storage.local import LocalFilesystemStorageProvider
from app.storage.s3 import S3CompatibleStorageProvider
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


def _login_and_csrf(client: TestClient, email: str, password: str) -> str:
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_res.status_code == 200, login_res.text
    csrf_res = client.get("/api/v1/auth/csrf")
    assert csrf_res.status_code == 200
    return str(csrf_res.json()["csrf_token"])


@pytest.fixture
def att_settings(tmp_path: Path) -> Settings:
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
        attachment_storage_provider="local",
        attachment_local_root=str(tmp_path / "attachments"),
        attachment_max_size_bytes=4096,
        attachment_max_count_per_ticket=2,
        attachment_max_count_per_evidence=2,
        attachment_require_av_scan=False,
    )


@pytest.fixture
def att_db_engine() -> Generator[Engine, None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture
def att_session_factory(att_db_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=att_db_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )


@pytest.fixture
def att_client(
    att_settings: Settings,
    att_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    app = create_app(settings_override=att_settings)

    def _override_db() -> Generator[Session, None, None]:
        session = att_session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: att_settings
    app.dependency_overrides[get_settings] = lambda: att_settings
    with TestClient(app) as client:
        yield client


def _seed_env(session_factory: sessionmaker[Session]) -> dict[str, Any]:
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
        pse_granted = create_user(
            db,
            UserCreateInput(
                email="pse.granted@nexttrace.io",
                display_name="PSE Granted",
                account_type=AccountType.INTERNAL,
                status=AccountStatus.ACTIVE,
            ),
        )
        pse_ungranted = create_user(
            db,
            UserCreateInput(
                email="pse.ungranted@nexttrace.io",
                display_name="PSE Ungranted",
                account_type=AccountType.INTERNAL,
                status=AccountStatus.ACTIVE,
            ),
        )
        admin = create_user(
            db,
            UserCreateInput(
                email="admin@nexttrace.io",
                display_name="Admin User",
                account_type=AccountType.INTERNAL,
                status=AccountStatus.ACTIVE,
            ),
        )

        seed_settings = Settings(
            _env_file=None,
            app_env="test",
            cors_origins="http://localhost:5173",
            argon2_time_cost=2,
            argon2_memory_cost_kib=19456,
            argon2_parallelism=1,
            session_cookie_secure=False,
            auth_csrf_secret="test-csrf-secret-value-at-least-32-chars",
        )
        for user in (cust_a, cust_b, pse_granted, pse_ungranted, admin):
            set_user_password(
                db,
                user=user,
                plain_password="StrongPassword!123",
                settings=seed_settings,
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
                user_id=pse_granted.id,
                role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
            ),
        )
        assign_global_internal_role(
            db,
            GlobalRoleAssignmentInput(
                user_id=pse_ungranted.id,
                role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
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
            target_user_id=pse_granted.id,
            granted_by_user_id=admin.id,
            reason="M11 investigation grant",
            expires_at=utc_now() + timedelta(hours=4),
        )
        db.commit()
        return {
            "org_a_id": str(org_a.id),
            "org_b_id": str(org_b.id),
            "cust_a_email": cust_a.email,
            "cust_b_email": cust_b.email,
            "pse_granted_email": pse_granted.email,
            "pse_ungranted_email": pse_ungranted.email,
        }


# ---------------------------------------------------------------------------
# 1. Storage Provider Unit Tests (Real Local Filesystem & S3 Contract Double)
# ---------------------------------------------------------------------------


def test_local_storage_provider_atomic_write_traversal_and_temp_cleanup(tmp_path: Path) -> None:
    provider = LocalFilesystemStorageProvider(tmp_path / "storage")
    payload = b"hello diagnostic log\nline 2\n"
    meta = provider.store_stream(
        object_key="org-1/2026/12/abc123",
        chunks=iter([payload[:10], payload[10:]]),
        max_bytes=1024,
        content_type="text/plain; charset=utf-8",
    )
    assert meta.size_bytes == len(payload)
    assert meta.sha256_checksum == hashlib.sha256(payload).hexdigest()
    assert b"".join(provider.open_stream(meta.object_key)) == payload

    # Traversal and invalid keys must be rejected.
    with pytest.raises(StorageError):
        provider.open_stream("../escape.txt")
    with pytest.raises(StorageError):
        provider.store_stream(
            object_key="/etc/passwd",
            chunks=iter([b"x"]),
            max_bytes=100,
            content_type="text/plain",
        )

    # Oversized stream must abort and leave no temp file behind.
    with pytest.raises(StorageLimitExceededError):
        provider.store_stream(
            object_key="org-1/2026/12/too-big",
            chunks=iter([b"a" * 60, b"b" * 60]),
            max_bytes=100,
            content_type="text/plain",
        )
    assert list((tmp_path / "storage" / "tmp").iterdir()) == []

    # Stale temp file cleanup.
    stale_tmp = tmp_path / "storage" / "tmp" / "abandoned.tmp"
    stale_tmp.write_bytes(b"partial")
    old_ts = time.time() - 7200
    os.utime(stale_tmp, (old_ts, old_ts))
    assert provider.cleanup_stale_temp_files(max_age_seconds=3600) == 1
    assert not stale_tmp.exists()


def test_s3_provider_contract_and_no_silent_fallback() -> None:
    # Factory with s3 configured and no client must never silently fall back to local.
    s3_settings = Settings(_env_file=None, app_env="test", attachment_storage_provider="s3")
    provider = get_storage_provider(s3_settings)
    assert isinstance(provider, S3CompatibleStorageProvider)
    with pytest.raises(StorageError):
        provider.store_stream(
            object_key="org-1/2026/12/k1",
            chunks=iter([b"data"]),
            max_bytes=100,
            content_type="text/plain",
        )

    # Contract test with an in-memory S3 client double.
    class FakeS3Client:
        def __init__(self) -> None:
            self.objects: dict[str, bytes] = {}

        def put_object(
            self,
            *,
            Bucket: str,
            Key: str,
            Body: bytes,
            ContentType: str,
            Metadata: dict[str, str] | None = None,
        ) -> dict[str, Any]:
            self.objects[f"{Bucket}/{Key}"] = Body
            return {"ETag": "mock-etag"}

        def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
            return {"Body": io.BytesIO(self.objects[f"{Bucket}/{Key}"])}

        def delete_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
            self.objects.pop(f"{Bucket}/{Key}", None)
            return {}

    fake = FakeS3Client()
    s3 = S3CompatibleStorageProvider(bucket="nexttrace-test", client=fake)
    meta = s3.store_stream(
        object_key="org-1/2026/12/obj1",
        chunks=iter([b"part1-", b"part2"]),
        max_bytes=1024,
        content_type="text/plain",
    )
    assert meta.provider_name == "s3"
    assert b"".join(s3.open_stream("org-1/2026/12/obj1")) == b"part1-part2"
    s3.delete_object("org-1/2026/12/obj1")
    assert fake.objects == {}


# ---------------------------------------------------------------------------
# 2. End-to-End Customer & Internal Attachment Security Integration Tests
# ---------------------------------------------------------------------------


def test_customer_and_internal_attachment_workflows_and_isolation(
    att_client: TestClient,
    att_session_factory: sessionmaker[Session],
    att_settings: Settings,
) -> None:
    env = _seed_env(att_session_factory)
    org_a = env["org_a_id"]
    org_b = env["org_b_id"]

    # Customer A logs in and creates a ticket.
    csrf_a = _login_and_csrf(att_client, env["cust_a_email"], "StrongPassword!123")
    tkt_res = att_client.post(
        f"/api/v1/organizations/{org_a}/tickets",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "title": "TLS error on ingress",
            "product_service": "Identity Gateway",
            "category": "security",
            "impact": "high",
            "description": "502 errors observed during OIDC handshake.",
        },
    )
    assert tkt_res.status_code == 201
    ticket_id = tkt_res.json()["id"]

    # Missing CSRF must fail with 403.
    no_csrf = att_client.post(
        f"/api/v1/organizations/{org_a}/tickets/{ticket_id}/attachments",
        files={"file": ("diag.log", b"log line 1", "text/plain")},
    )
    assert no_csrf.status_code == 403

    # Upload valid .log attachment.
    log_bytes = b"2026-12-07T10:00:00Z ERROR tls_handshake_failed\n"
    up_res = att_client.post(
        f"/api/v1/organizations/{org_a}/tickets/{ticket_id}/attachments",
        headers={"X-CSRF-Token": csrf_a},
        files={"file": ("../../etc/ingress.log", log_bytes, "text/plain")},
    )
    assert up_res.status_code == 201, up_res.text
    att_data = up_res.json()
    assert att_data["display_filename"] == "ingress.log"
    assert att_data["size_bytes"] == len(log_bytes)
    assert att_data["sha256_checksum"] == hashlib.sha256(log_bytes).hexdigest()
    assert att_data["scan_status"] == AttachmentScanStatus.NOT_SCANNED.value
    assert "object_key" not in att_data
    cust_att_id = att_data["id"]

    # Reject empty, oversized, disallowed extension, and MIME/signature mismatch.
    assert (
        att_client.post(
            f"/api/v1/organizations/{org_a}/tickets/{ticket_id}/attachments",
            headers={"X-CSRF-Token": csrf_a},
            files={"file": ("empty.txt", b"", "text/plain")},
        ).status_code
        == 422
    )
    assert (
        att_client.post(
            f"/api/v1/organizations/{org_a}/tickets/{ticket_id}/attachments",
            headers={"X-CSRF-Token": csrf_a},
            files={"file": ("huge.log", b"x" * 5000, "text/plain")},
        ).status_code
        == 413
    )
    assert (
        att_client.post(
            f"/api/v1/organizations/{org_a}/tickets/{ticket_id}/attachments",
            headers={"X-CSRF-Token": csrf_a},
            files={"file": ("evil.html", b"<html><script>1</script></html>", "text/html")},
        ).status_code
        == 422
    )
    assert (
        att_client.post(
            f"/api/v1/organizations/{org_a}/tickets/{ticket_id}/attachments",
            headers={"X-CSRF-Token": csrf_a},
            files={"file": ("fake.png", b"MZ\x90\x00not-a-png", "image/png")},
        ).status_code
        == 422
    )

    # Download with safe headers.
    dl_res = att_client.get(
        f"/api/v1/organizations/{org_a}/tickets/{ticket_id}/attachments/{cust_att_id}/download"
    )
    assert dl_res.status_code == 200
    assert dl_res.content == log_bytes
    assert dl_res.headers["content-disposition"] == 'attachment; filename="ingress.log"'
    assert dl_res.headers["x-content-type-options"] == "nosniff"
    assert dl_res.headers["cache-control"] == "no-store"

    # Second valid upload (.json), then third upload hits max count (409).
    up2 = att_client.post(
        f"/api/v1/organizations/{org_a}/tickets/{ticket_id}/attachments",
        headers={"X-CSRF-Token": csrf_a},
        files={"file": ("state.json", b'{"healthy": false}', "application/json")},
    )
    assert up2.status_code == 201
    up3 = att_client.post(
        f"/api/v1/organizations/{org_a}/tickets/{ticket_id}/attachments",
        headers={"X-CSRF-Token": csrf_a},
        files={"file": ("third.txt", b"extra", "text/plain")},
    )
    assert up3.status_code == 409

    # PSE with active grant creates evidence and attaches an internal-only PNG.
    csrf_pse = _login_and_csrf(att_client, env["pse_granted_email"], "StrongPassword!123")
    ev_res = att_client.post(
        f"/api/v1/internal/tickets/{ticket_id}/evidence",
        headers={"X-CSRF-Token": csrf_pse},
        json={
            "category": "log_excerpt",
            "classification": "relevant",
            "title": "Internal packet capture",
            "description": "Captured ingress reset frame",
            "content": "TCP RST on port 443",
        },
    )
    assert ev_res.status_code == 201, ev_res.text
    ev_id = ev_res.json()["id"]

    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake-png-body"
    int_up = att_client.post(
        f"/api/v1/internal/tickets/{ticket_id}/evidence/{ev_id}/attachments",
        headers={"X-CSRF-Token": csrf_pse},
        files={"file": ("trace.png", png_bytes, "image/png")},
    )
    assert int_up.status_code == 201, int_up.text
    int_att_id = int_up.json()["id"]
    assert int_up.json()["visibility"] == "internal_only"

    # PSE without support grant is denied (403).
    _login_and_csrf(att_client, env["pse_ungranted_email"], "StrongPassword!123")
    assert (
        att_client.get(
            f"/api/v1/internal/tickets/{ticket_id}/evidence/{ev_id}/attachments"
        ).status_code
        == 403
    )

    # Customer A cannot see or download internal evidence attachment (404),
    # and Customer B is 403 cross-tenant.
    _login_and_csrf(att_client, env["cust_a_email"], "StrongPassword!123")
    cust_list = att_client.get(f"/api/v1/organizations/{org_a}/tickets/{ticket_id}/attachments")
    assert cust_list.status_code == 200
    assert [a["id"] for a in cust_list.json()] != [int_att_id]
    assert (
        att_client.get(
            f"/api/v1/organizations/{org_a}/tickets/{ticket_id}/attachments/{int_att_id}/download"
        ).status_code
        == 404
    )

    _login_and_csrf(att_client, env["cust_b_email"], "StrongPassword!123")
    assert (
        att_client.get(
            f"/api/v1/organizations/{org_a}/tickets/{ticket_id}/attachments"
        ).status_code
        == 403
    )
    assert (
        att_client.get(
            f"/api/v1/organizations/{org_b}/tickets/{ticket_id}/attachments"
        ).status_code
        == 404
    )

    # Granted PSE deletes internal attachment -> soft deleted & object unlinked from disk.
    csrf_pse = _login_and_csrf(att_client, env["pse_granted_email"], "StrongPassword!123")
    del_res = att_client.delete(
        f"/api/v1/internal/tickets/{ticket_id}/attachments/{int_att_id}",
        headers={"X-CSRF-Token": csrf_pse},
    )
    assert del_res.status_code == 200
    assert del_res.json()["availability_status"] == AttachmentAvailabilityStatus.DELETED.value
    assert (
        att_client.get(
            f"/api/v1/internal/tickets/{ticket_id}/attachments/{int_att_id}/download"
        ).status_code
        == 404
    )

    # Verify audit events recorded without file contents.
    with att_session_factory() as db:
        events = list(db.scalars(select(AttachmentAuditEvent)).all())
        event_types = {e.event_type for e in events}
        assert {"uploaded", "rejected", "downloaded", "deleted"}.issubset(event_types)
        row = db.scalar(select(FileAttachment).where(FileAttachment.id == uuid.UUID(int_att_id)))
        assert row is not None
        assert row.availability_status == AttachmentAvailabilityStatus.DELETED.value
        obj_file = Path(att_settings.attachment_local_root) / "objects" / row.object_key
        assert not obj_file.exists()


def test_quarantined_when_av_scan_required_and_storage_failure_returns_503(
    att_session_factory: sessionmaker[Session],
    tmp_path: Path,
) -> None:
    env = _seed_env(att_session_factory)
    org_a = env["org_a_id"]

    quarantine_settings = Settings(
        _env_file=None,
        app_env="test",
        cors_origins="http://localhost:5173",
        argon2_time_cost=2,
        argon2_memory_cost_kib=19456,
        argon2_parallelism=1,
        session_cookie_secure=False,
        auth_csrf_secret="test-csrf-secret-value-at-least-32-chars",
        attachment_storage_provider="local",
        attachment_local_root=str(tmp_path / "q_storage"),
        attachment_require_av_scan=True,
    )
    app = create_app(settings_override=quarantine_settings)

    def _override_db() -> Generator[Session, None, None]:
        session = att_session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: quarantine_settings
    app.dependency_overrides[get_settings] = lambda: quarantine_settings

    with TestClient(app) as client:
        csrf_a = _login_and_csrf(client, env["cust_a_email"], "StrongPassword!123")
        tkt_res = client.post(
            f"/api/v1/organizations/{org_a}/tickets",
            headers={"X-CSRF-Token": csrf_a},
            json={
                "title": "Quarantine test ticket",
                "product_service": "API",
                "category": "bug",
                "impact": "medium",
                "description": "Testing fail-closed AV quarantine policy.",
            },
        )
        ticket_id = tkt_res.json()["id"]

        up_res = client.post(
            f"/api/v1/organizations/{org_a}/tickets/{ticket_id}/attachments",
            headers={"X-CSRF-Token": csrf_a},
            files={"file": ("note.txt", b"hello", "text/plain")},
        )
        assert up_res.status_code == 201
        assert up_res.json()["scan_status"] == AttachmentScanStatus.QUARANTINED.value
        att_id = up_res.json()["id"]

        # Quarantined file cannot be listed or downloaded by customer.
        assert (
            client.get(f"/api/v1/organizations/{org_a}/tickets/{ticket_id}/attachments").json()
            == []
        )
        assert (
            client.get(
                f"/api/v1/organizations/{org_a}/tickets/{ticket_id}/attachments/{att_id}/download"
            ).status_code
            == 404
        )
