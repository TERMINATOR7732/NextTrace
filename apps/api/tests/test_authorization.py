"""Comprehensive tests for RBAC permission resolution, policies, dependencies, and audit."""

import logging
import uuid
from collections.abc import Generator, Iterator
from datetime import UTC, datetime, timedelta

import app.models  # noqa: F401
import pytest
from app.api.dependencies import get_app_settings, get_db
from app.authorization import (
    AuthorizationSubject,
    PermissionMatchMode,
    build_authorization_subject,
    evaluate_global_permission_policy,
    evaluate_global_role_policy,
    evaluate_organization_permission_policy,
    evaluate_permission_policy,
    require_authenticated_user,
    require_global_role,
    require_organization_membership,
    require_permission,
)
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.main import create_app
from app.models.auth import AuthAuditEvent, UserSession
from app.models.enums import (
    AccountStatus,
    AccountType,
    AuthEventType,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
)
from app.models.membership import OrganizationMembership
from app.models.organization import Organization
from app.models.role import Role, RolePermission
from app.models.user import User
from app.schemas.authorization import GlobalRoleAssignmentInput
from app.schemas.identity import UserCreateInput
from app.schemas.membership import MembershipCreateInput
from app.schemas.organization import OrganizationCreateInput
from app.security.tokens import hash_session_token
from app.services.auth import AuthContext, set_user_password
from app.services.identity import assign_global_internal_role, create_user
from app.services.membership import create_organization_membership
from app.services.organization import create_organization
from app.services.role_catalog import seed_role_and_permission_catalog
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, delete, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def authz_settings() -> Settings:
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


def _mount_test_routes(app: FastAPI) -> None:
    @app.get("/_test/auth-only")
    def _auth_only(ctx: AuthContext = Depends(require_authenticated_user)) -> dict[str, str]:
        return {"user_id": str(ctx.user.id)}

    @app.get("/_test/internal/admin")
    def _global_admin(
        subject: AuthorizationSubject = Depends(require_global_role(RoleKey.PLATFORM_ADMIN)),
    ) -> dict[str, str]:
        return {"user_id": str(subject.user_id)}

    @app.get("/_test/internal/support-any")
    def _support_any(
        subject: AuthorizationSubject = Depends(
            require_global_role(
                RoleKey.SUPPORT_MANAGER,
                RoleKey.PRODUCT_SUPPORT_ENGINEER,
                match=PermissionMatchMode.ANY,
            )
        ),
    ) -> dict[str, str]:
        return {"user_id": str(subject.user_id)}

    @app.get("/_test/internal/diagnostics")
    def _global_perm(
        subject: AuthorizationSubject = Depends(
            require_permission("support.tickets.read", "support.diagnostics.execute")
        ),
    ) -> dict[str, str]:
        return {"user_id": str(subject.user_id)}

    @app.get("/_test/orgs/{organization_id}/member")
    def _org_member(
        subject: AuthorizationSubject = Depends(require_organization_membership()),
    ) -> dict[str, str]:
        assert subject.organization_context is not None
        return {"organization_id": str(subject.organization_context.organization_id)}

    @app.post("/_test/orgs/{organization_id}/tickets")
    def _org_create_ticket(
        subject: AuthorizationSubject = Depends(
            require_permission("customer.tickets.create", organization_scoped=True)
        ),
    ) -> dict[str, str]:
        assert subject.organization_context is not None
        return {"role": subject.organization_context.role_key.value}

    @app.post("/_test/orgs/{organization_id}/members")
    def _org_manage_members(
        subject: AuthorizationSubject = Depends(
            require_permission(
                "customer.tickets.read",
                "customer.members.manage",
                organization_scoped=True,
                match=PermissionMatchMode.ALL,
            )
        ),
    ) -> dict[str, str]:
        assert subject.organization_context is not None
        return {"role": subject.organization_context.role_key.value}


@pytest.fixture
def authz_env(
    authz_settings: Settings,
) -> Iterator[tuple[TestClient, sessionmaker[Session], Settings]]:
    engine: Engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fk(dbapi_conn: object, _record: object) -> None:
        cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with factory() as session:
        seed_role_and_permission_catalog(session)
        session.commit()

    get_settings.cache_clear()
    app = create_app(settings_override=authz_settings)
    _mount_test_routes(app)

    def _override_db() -> Generator[Session, None, None]:
        session = factory()
        try:
            yield session
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_app_settings] = lambda: authz_settings
    app.dependency_overrides[get_db] = _override_db

    with TestClient(app) as client:
        yield client, factory, authz_settings

    Base.metadata.drop_all(engine)
    engine.dispose()


def _create_user_with_password(
    factory: sessionmaker[Session],
    settings: Settings,
    *,
    email: str,
    account_type: AccountType,
    status: AccountStatus = AccountStatus.ACTIVE,
    global_role: RoleKey | None = None,
) -> User:
    with factory() as session:
        user_read = create_user(
            session,
            UserCreateInput(
                email=email,
                display_name=email.split("@")[0],
                account_type=account_type,
                status=status,
            ),
        )
        user = session.get(User, user_read.id)
        assert user is not None
        set_user_password(
            session,
            user=user,
            plain_password="valid-passphrase-2026",
            settings=settings,
        )
        if global_role is not None:
            assign_global_internal_role(
                session,
                GlobalRoleAssignmentInput(user_id=user.id, role_key=global_role),
            )
        session.commit()
        session.refresh(user)
        return user


def _login_as(client: TestClient, email: str) -> str:
    client.cookies.clear()
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "valid-passphrase-2026"},
    )
    assert resp.status_code == 200
    cookie = resp.cookies.get("nexttrace_session")
    assert cookie is not None
    return cookie


def test_authentication_boundary_rejects_missing_invalid_revoked_expired_inactive(
    authz_env: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, factory, settings = authz_env
    user = _create_user_with_password(
        factory,
        settings,
        email="pse@nexttrace.io",
        account_type=AccountType.INTERNAL,
        global_role=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )

    # Unauthenticated -> 401
    assert client.get("/_test/auth-only").status_code == 401
    assert client.get("/_test/internal/diagnostics").status_code == 401

    # Invalid session -> 401
    client.cookies.set(settings.session_cookie_name, "nonexistent-session-token")
    assert client.get("/_test/auth-only").status_code == 401

    # Valid session works
    token = _login_as(client, "pse@nexttrace.io")
    assert client.get("/_test/auth-only").status_code == 200

    # Expired session -> 401
    with factory() as session:
        db_sess = session.scalar(
            select(UserSession).where(UserSession.token_hash == hash_session_token(token))
        )
        assert db_sess is not None
        db_sess.idle_expires_at = datetime.now(UTC) - timedelta(seconds=10)
        session.commit()
    assert client.get("/_test/auth-only").status_code == 401

    # Revoked session -> 401
    token_2 = _login_as(client, "pse@nexttrace.io")
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    logout_resp = client.post("/api/v1/auth/logout", headers={settings.csrf_header_name: csrf})
    assert logout_resp.status_code == 200
    client.cookies.set(settings.session_cookie_name, token_2)
    assert client.get("/_test/auth-only").status_code == 401

    # Inactive user -> 401
    _login_as(client, "pse@nexttrace.io")
    with factory() as session:
        db_user = session.get(User, user.id)
        assert db_user is not None
        db_user.status = AccountStatus.SUSPENDED.value
        session.commit()
    assert client.get("/_test/internal/diagnostics").status_code == 401


def test_organization_membership_and_cross_org_isolation(
    authz_env: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, factory, settings = authz_env
    alice = _create_user_with_password(
        factory,
        settings,
        email="alice@acme.com",
        account_type=AccountType.CUSTOMER,
    )
    with factory() as session:
        org_a = create_organization(
            session,
            OrganizationCreateInput(name="Acme A", slug="acme-a"),
        )
        org_b = create_organization(
            session,
            OrganizationCreateInput(name="Beta B", slug="beta-b"),
        )
        org_c = create_organization(
            session,
            OrganizationCreateInput(name="Gamma C", slug="gamma-c"),
        )
        create_organization_membership(
            session,
            MembershipCreateInput(
                organization_id=org_a.id,
                user_id=alice.id,
                role_key=RoleKey.CUSTOMER_USER,
                status=MembershipStatus.ACTIVE,
            ),
        )
        create_organization_membership(
            session,
            MembershipCreateInput(
                organization_id=org_c.id,
                user_id=alice.id,
                role_key=RoleKey.CUSTOMER_ADMIN,
                status=MembershipStatus.INVITED,
            ),
        )
        session.commit()

    _login_as(client, "alice@acme.com")

    # Active membership in Org A succeeds
    assert client.get(f"/_test/orgs/{org_a.id}/member").status_code == 200
    assert client.post(f"/_test/orgs/{org_a.id}/tickets").status_code == 200

    # Customer User lacks customer.members.manage in Org A -> 403
    assert client.post(f"/_test/orgs/{org_a.id}/members").status_code == 403

    # Membership in Org A does NOT grant access to Org B -> 403
    assert client.get(f"/_test/orgs/{org_b.id}/member").status_code == 403
    assert client.post(f"/_test/orgs/{org_b.id}/tickets").status_code == 403

    # Invited (inactive) membership in Org C -> 403
    assert client.get(f"/_test/orgs/{org_c.id}/member").status_code == 403

    # Suspended organization invalidates membership -> 403
    with factory() as session:
        db_org_a = session.get(Organization, org_a.id)
        assert db_org_a is not None
        db_org_a.status = OrganizationStatus.SUSPENDED.value
        session.commit()
    assert client.get(f"/_test/orgs/{org_a.id}/member").status_code == 403

    # Invalid org UUID -> 422
    assert client.get("/_test/orgs/not-a-uuid/member").status_code == 422


def test_permission_policies_and_missing_role_permission_link(
    authz_env: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, factory, settings = authz_env
    cust_admin = _create_user_with_password(
        factory,
        settings,
        email="cadmin@acme.com",
        account_type=AccountType.CUSTOMER,
    )
    pse = _create_user_with_password(
        factory,
        settings,
        email="pse2@nexttrace.io",
        account_type=AccountType.INTERNAL,
        global_role=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )
    with factory() as session:
        org = create_organization(session, OrganizationCreateInput(name="Acme", slug="acme-perm"))
        create_organization_membership(
            session,
            MembershipCreateInput(
                organization_id=org.id,
                user_id=cust_admin.id,
                role_key=RoleKey.CUSTOMER_ADMIN,
                status=MembershipStatus.ACTIVE,
            ),
        )
        session.commit()

    # Pure policy checks: ALL, ANY, unknown, wildcard, empty -> deny by default
    with factory() as session:
        orm_pse = session.get(User, pse.id)
        orm_cust = session.get(User, cust_admin.id)
        assert orm_pse is not None and orm_cust is not None

        pse_subject = build_authorization_subject(session, user=orm_pse)
        cust_subject = build_authorization_subject(session, user=orm_cust, organization_id=org.id)

        assert evaluate_global_permission_policy(
            pse_subject,
            ("support.tickets.read", "support.diagnostics.execute"),
            match=PermissionMatchMode.ALL,
        ) is True
        assert evaluate_global_permission_policy(
            pse_subject,
            ("support.tickets.read", "platform.users.manage"),
            match=PermissionMatchMode.ALL,
        ) is False
        assert evaluate_global_permission_policy(
            pse_subject,
            ("support.tickets.read", "platform.users.manage"),
            match=PermissionMatchMode.ANY,
        ) is True
        assert evaluate_global_permission_policy(pse_subject, ("unknown.perm",)) is False
        assert evaluate_global_permission_policy(pse_subject, ("*",)) is False
        assert evaluate_global_permission_policy(pse_subject, ()) is False
        assert evaluate_global_role_policy(pse_subject, ()) is False
        assert (
            evaluate_permission_policy(
                cust_subject, ("customer.tickets.read",), organization_id=org.id
            )
            is True
        )

    # Customer Admin has both customer.tickets.read and customer.members.manage
    _login_as(client, "cadmin@acme.com")
    assert client.post(f"/_test/orgs/{org.id}/members").status_code == 200

    # Removing role-permission link immediately denies access
    with factory() as session:
        role = session.scalar(select(Role).where(Role.key == RoleKey.CUSTOMER_ADMIN.value))
        assert role is not None
        session.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
        session.commit()
    assert client.post(f"/_test/orgs/{org.id}/members").status_code == 403


def test_global_role_and_customer_internal_separation(
    authz_env: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, factory, settings = authz_env
    _create_user_with_password(
        factory,
        settings,
        email="admin@nexttrace.io",
        account_type=AccountType.INTERNAL,
        global_role=RoleKey.PLATFORM_ADMIN,
    )
    _create_user_with_password(
        factory,
        settings,
        email="manager@nexttrace.io",
        account_type=AccountType.INTERNAL,
        global_role=RoleKey.SUPPORT_MANAGER,
    )
    cust = _create_user_with_password(
        factory,
        settings,
        email="cust@acme.com",
        account_type=AccountType.CUSTOMER,
    )
    with factory() as session:
        org = create_organization(session, OrganizationCreateInput(name="OrgSep", slug="org-sep"))
        create_organization_membership(
            session,
            MembershipCreateInput(
                organization_id=org.id,
                user_id=cust.id,
                role_key=RoleKey.CUSTOMER_ADMIN,
                status=MembershipStatus.ACTIVE,
            ),
        )
        session.commit()

    # Platform Admin passes global admin check, fails support diagnostics
    _login_as(client, "admin@nexttrace.io")
    assert client.get("/_test/internal/admin").status_code == 200
    assert client.get("/_test/internal/diagnostics").status_code == 403
    # Internal user without customer membership cannot access org-scoped endpoint
    assert client.get(f"/_test/orgs/{org.id}/member").status_code == 403

    # Support Manager passes ANY(SUPPORT_MANAGER, PSE), fails PLATFORM_ADMIN
    _login_as(client, "manager@nexttrace.io")
    assert client.get("/_test/internal/support-any").status_code == 200
    assert client.get("/_test/internal/admin").status_code == 403

    # Customer Admin cannot access global internal roles or internal permissions
    _login_as(client, "cust@acme.com")
    assert client.get("/_test/internal/admin").status_code == 403
    assert client.get("/_test/internal/support-any").status_code == 403
    assert client.get("/_test/internal/diagnostics").status_code == 403


def test_tampering_and_privilege_escalation_attempts_are_denied(
    authz_env: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, factory, settings = authz_env
    cust = _create_user_with_password(
        factory,
        settings,
        email="tamper@acme.com",
        account_type=AccountType.CUSTOMER,
    )
    with factory() as session:
        org_1 = create_organization(session, OrganizationCreateInput(name="Org1", slug="org-one"))
        org_2 = create_organization(session, OrganizationCreateInput(name="Org2", slug="org-two"))
        create_organization_membership(
            session,
            MembershipCreateInput(
                organization_id=org_1.id,
                user_id=cust.id,
                role_key=RoleKey.CUSTOMER_USER,
                status=MembershipStatus.ACTIVE,
            ),
        )
        session.commit()

    _login_as(client, "tamper@acme.com")

    tamper_headers = {
        "X-Role": "platform_admin",
        "X-Roles": "platform_admin,support_manager",
        "X-Permissions": "platform.users.manage,*",
        "X-Organization-Role": "customer_admin",
        "X-User-ID": str(uuid.uuid4()),
    }
    tamper_params = {
        "role": "platform_admin",
        "permissions": "platform.users.manage",
        "organization_id": str(org_2.id),
    }

    assert (
        client.get(
            "/_test/internal/admin",
            headers=tamper_headers,
            params=tamper_params,
        ).status_code
        == 403
    )
    assert client.post(
        f"/_test/orgs/{org_1.id}/members",
        headers=tamper_headers,
        params=tamper_params,
        json={"role": "customer_admin", "permissions": ["customer.members.manage"]},
    ).status_code == 403
    assert client.get(
        f"/_test/orgs/{org_2.id}/member",
        headers=tamper_headers,
        params=tamper_params,
    ).status_code == 403

    # Manipulating membership to REMOVED immediately denies access
    with factory() as session:
        mem = session.scalar(
            select(OrganizationMembership).where(OrganizationMembership.user_id == cust.id)
        )
        assert mem is not None
        mem.status = MembershipStatus.REMOVED.value
        session.commit()
    assert client.get(f"/_test/orgs/{org_1.id}/member").status_code == 403


def test_authorization_denial_is_audited_and_audit_failure_never_grants_access(
    authz_env: tuple[TestClient, sessionmaker[Session], Settings],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, factory, settings = authz_env
    user = _create_user_with_password(
        factory,
        settings,
        email="audit@nexttrace.io",
        account_type=AccountType.INTERNAL,
        global_role=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )
    caplog.set_level(logging.INFO)
    raw_token = _login_as(client, "audit@nexttrace.io")

    # Denied request records authz_denied event
    denied = client.get("/_test/internal/admin")
    assert denied.status_code == 403
    assert denied.json()["error"]["message"] == "Insufficient permissions"

    with factory() as session:
        events = list(
            session.scalars(
                select(AuthAuditEvent).where(
                    AuthAuditEvent.user_id == user.id,
                    AuthAuditEvent.event_type == AuthEventType.AUTHZ_DENIED.value,
                )
            ).all()
        )
        assert len(events) == 1
        assert events[0].outcome == "failure"
        assert events[0].session_id is not None

    # Audit failure must NEVER grant access
    def _boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("audit storage offline")

    monkeypatch.setattr("app.repositories.auth.AuthAuditRepository.record", _boom)
    still_denied = client.get("/_test/internal/admin")
    assert still_denied.status_code == 403

    # Raw session token never logged
    combined_logs = "\n".join(record.getMessage() for record in caplog.records)
    assert raw_token not in combined_logs

    # Direct policy check on non-matching org returns False
    with factory() as session:
        orm_user = session.get(User, user.id)
        assert orm_user is not None
        subj = build_authorization_subject(session, user=orm_user)
        assert evaluate_organization_permission_policy(
            subj, uuid.uuid4(), ("customer.tickets.read",)
        ) is False
