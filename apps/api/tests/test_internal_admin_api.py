"""Authorization and functional tests for Platform Admin APIs (M15)."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import app.models  # noqa: F401
from app.api.dependencies import get_app_settings, get_db
from app.core.config import Settings
from app.database.base import Base
from app.main import create_app
from app.models.enums import (
    AccountStatus,
    AccountType,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
)
from app.models.role import Role, UserGlobalRole
from app.models.support_grant import OrganizationSupportGrant
from app.schemas.identity import UserCreateInput
from app.schemas.membership import MembershipCreateInput
from app.schemas.organization import OrganizationCreateInput
from app.services.auth import set_user_password
from app.services.identity import create_user
from app.services.membership import create_organization_membership
from app.services.organization import create_organization
from app.services.role_catalog import seed_role_and_permission_catalog
from app.services.support_access import grant_internal_support_access
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


def _setup_sqlite() -> tuple[sessionmaker[Session], object]:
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

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return factory, engine


def _admin_test_settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        cors_origins="http://localhost:5173",
        argon2_time_cost=2,
        argon2_memory_cost_kib=19456,
        argon2_parallelism=1,
        session_cookie_secure=False,
        auth_csrf_secret="m15-csrf-key-9xK2mP7qR4tV8wZ1bN5cD3fG6hJ0kL",
        rate_limit_enabled=False,
    )


def test_platform_admin_endpoints_rbac_isolation_and_grant_revocation() -> None:
    factory, engine = _setup_sqlite()
    settings = _admin_test_settings()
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
                    name="Acme Enterprise",
                    slug="acme-ent",
                    status=OrganizationStatus.ACTIVE,
                ),
            )
            admin = create_user(
                s,
                UserCreateInput(
                    email="admin@nexttrace.io",
                    display_name="Platform Admin",
                    account_type=AccountType.INTERNAL,
                    status=AccountStatus.ACTIVE,
                ),
            )
            pse = create_user(
                s,
                UserCreateInput(
                    email="pse@nexttrace.io",
                    display_name="Support Engineer",
                    account_type=AccountType.INTERNAL,
                    status=AccountStatus.ACTIVE,
                ),
            )
            cust = create_user(
                s,
                UserCreateInput(
                    email="cust@acme.example",
                    display_name="Customer User",
                    account_type=AccountType.CUSTOMER,
                    status=AccountStatus.ACTIVE,
                ),
            )
            admin_role = s.scalar(select(Role).where(Role.key == RoleKey.PLATFORM_ADMIN.value))
            pse_role = s.scalar(
                select(Role).where(Role.key == RoleKey.PRODUCT_SUPPORT_ENGINEER.value)
            )
            assert admin_role is not None and pse_role is not None
            s.add(UserGlobalRole(user_id=admin.id, role_id=admin_role.id))
            s.add(UserGlobalRole(user_id=pse.id, role_id=pse_role.id))

            set_user_password(s, user=admin, plain_password="StrongPassword!123", settings=settings)
            set_user_password(s, user=pse, plain_password="StrongPassword!123", settings=settings)
            set_user_password(s, user=cust, plain_password="StrongPassword!123", settings=settings)

            create_organization_membership(
                s,
                MembershipCreateInput(
                    organization_id=org.id,
                    user_id=cust.id,
                    role_key=RoleKey.CUSTOMER_ADMIN,
                    status=MembershipStatus.ACTIVE,
                ),
            )
            grant = grant_internal_support_access(
                s,
                organization_id=org.id,
                target_user_id=pse.id,
                granted_by_user_id=admin.id,
                reason="Escalation investigation",
                expires_at=datetime.now(UTC) + timedelta(days=2),
            )
            s.add(
                OrganizationSupportGrant(
                    organization_id=org.id,
                    user_id=pse.id,
                    granted_by_user_id=admin.id,
                    reason="Historical expired grant",
                    expires_at=datetime.now(UTC) - timedelta(days=1),
                )
            )
            s.commit()
            grant_id = grant.id

        with TestClient(app) as client:
            # 1. Unauthenticated -> 401
            assert client.get("/api/v1/internal/admin/summary").status_code == 401

            # 2. Customer -> 403
            client.post(
                "/api/v1/auth/login",
                json={"email": "cust@acme.example", "password": "StrongPassword!123"},
            )
            for path in (
                "/api/v1/internal/admin/summary",
                "/api/v1/internal/admin/organizations",
                "/api/v1/internal/admin/users",
                "/api/v1/internal/admin/support-grants",
            ):
                assert client.get(path).status_code == 403

            # 3. Non-admin internal PSE -> 403
            client.post(
                "/api/v1/auth/login",
                json={"email": "pse@nexttrace.io", "password": "StrongPassword!123"},
            )
            assert client.get("/api/v1/internal/admin/summary").status_code == 403

            # 4. Platform Admin -> 200 across all admin routes, no secrets leaked
            client.post(
                "/api/v1/auth/login",
                json={"email": "admin@nexttrace.io", "password": "StrongPassword!123"},
            )
            csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]

            summary = client.get("/api/v1/internal/admin/summary")
            assert summary.status_code == 200
            assert summary.json()["organization_count"] == 1
            assert summary.json()["user_count"] == 3
            assert summary.json()["active_membership_count"] == 1
            assert summary.json()["active_support_grant_count"] == 1

            orgs_res = client.get("/api/v1/internal/admin/organizations?search=acme")
            assert orgs_res.status_code == 200
            assert orgs_res.json()["total"] == 1
            assert orgs_res.json()["items"][0]["slug"] == "acme-ent"

            users_res = client.get("/api/v1/internal/admin/users")
            assert users_res.status_code == 200
            assert users_res.json()["total"] == 3
            users_text = users_res.text
            assert "password_hash" not in users_text
            assert "token_hash" not in users_text
            assert "csrf_nonce" not in users_text

            grants_res = client.get("/api/v1/internal/admin/support-grants")
            assert grants_res.status_code == 200
            statuses = {g["status"] for g in grants_res.json()["items"]}
            assert statuses == {"active", "expired"}

            # Revoke requires CSRF and transitions status to revoked
            assert (
                client.post(f"/api/v1/internal/admin/support-grants/{grant_id}/revoke").status_code
                == 403
            )
            revoke_res = client.post(
                f"/api/v1/internal/admin/support-grants/{grant_id}/revoke",
                headers={"X-CSRF-Token": csrf},
            )
            assert revoke_res.status_code == 200
            assert revoke_res.json()["status"] == "revoked"
    finally:
        engine.dispose()  # type: ignore[attr-defined]
