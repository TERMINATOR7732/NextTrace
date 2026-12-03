"""Tests for multi-tenant isolation, internal PSE support grants, repositories, and concurrency."""

import asyncio
import uuid
from collections.abc import Generator, Iterator
from datetime import timedelta

import app.models  # noqa: F401
import pytest
from app.api.dependencies import get_app_settings, get_db
from app.core.config import Settings, get_settings
from app.core.domain_errors import DomainValidationError, RoleScopeViolationError
from app.database.base import Base
from app.main import create_app
from app.models.auth import AuthAuditEvent
from app.models.enums import (
    AccountStatus,
    AccountType,
    AuthEventType,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
)
from app.models.mixins import utc_now
from app.models.organization import Organization
from app.models.user import User
from app.repositories.membership import MembershipRepository
from app.schemas.authorization import GlobalRoleAssignmentInput
from app.schemas.identity import UserCreateInput
from app.schemas.membership import MembershipCreateInput
from app.schemas.organization import OrganizationCreateInput
from app.services.auth import set_user_password
from app.services.identity import assign_global_internal_role, create_user
from app.services.membership import create_organization_membership
from app.services.organization import create_organization
from app.services.role_catalog import seed_role_and_permission_catalog
from app.services.support_access import (
    grant_internal_support_access,
    revoke_internal_support_access,
)
from app.tenancy import (
    TenantAccessKind,
    TenantContext,
    bind_tenant_context,
    get_current_tenant_context,
)
from app.tenancy.dependencies import require_tenant_context, require_tenant_permission
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def tenant_settings() -> Settings:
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


def _mount_tenant_test_routes(app: FastAPI) -> None:
    @app.get("/_test/tenants/{organization_id}/memberships")
    def _list_memberships(
        tenant_ctx: TenantContext = Depends(require_tenant_context()),
        db: Session = Depends(get_db),
    ) -> dict[str, object]:
        rows = MembershipRepository(db).list_for_tenant(tenant_ctx)
        assert get_current_tenant_context() == tenant_ctx
        return {
            "organization_id": str(tenant_ctx.organization_id),
            "access_kind": tenant_ctx.access_kind.value,
            "count": len(rows),
        }

    @app.get("/_test/tenants/{organization_id}/memberships/{membership_id}")
    def _get_membership(
        membership_id: uuid.UUID,
        tenant_ctx: TenantContext = Depends(require_tenant_context()),
        db: Session = Depends(get_db),
    ) -> dict[str, str]:
        row = MembershipRepository(db).get_by_id_for_tenant(tenant_ctx, membership_id)
        return {"found": "true" if row is not None else "false"}

    @app.post("/_test/tenants/{organization_id}/tickets")
    def _create_ticket_check(
        tenant_ctx: TenantContext = Depends(
            require_tenant_permission("customer.tickets.create")
        ),
    ) -> dict[str, str]:
        return {"organization_id": str(tenant_ctx.organization_id)}

    @app.post("/_test/tenants/{organization_id}/support-inspect")
    def _support_inspect_check(
        tenant_ctx: TenantContext = Depends(
            require_tenant_permission("support.tickets.read")
        ),
    ) -> dict[str, str]:
        return {
            "organization_id": str(tenant_ctx.organization_id),
            "access_kind": tenant_ctx.access_kind.value,
        }


@pytest.fixture
def tenant_env(
    tenant_settings: Settings,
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
    app = create_app(settings_override=tenant_settings)
    _mount_tenant_test_routes(app)

    def _override_db() -> Generator[Session, None, None]:
        session = factory()
        try:
            yield session
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_app_settings] = lambda: tenant_settings
    app.dependency_overrides[get_db] = _override_db

    with TestClient(app) as client:
        yield client, factory, tenant_settings

    Base.metadata.drop_all(engine)
    engine.dispose()


def _create_user(
    factory: sessionmaker[Session],
    settings: Settings,
    *,
    email: str,
    account_type: AccountType,
    global_role: RoleKey | None = None,
) -> User:
    with factory() as session:
        user_read = create_user(
            session,
            UserCreateInput(
                email=email,
                display_name=email.split("@")[0],
                account_type=account_type,
                status=AccountStatus.ACTIVE,
            ),
        )
        user = session.get(User, user_read.id)
        assert user is not None
        set_user_password(
            session,
            user=user,
            plain_password="tenant-passphrase-2026",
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


def _login(client: TestClient, email: str) -> None:
    client.cookies.clear()
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "tenant-passphrase-2026"},
    )
    assert resp.status_code == 200


def test_customer_isolation_and_cross_tenant_repository_boundaries(
    tenant_env: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, factory, settings = tenant_env
    cust_a = _create_user(factory, settings, email="a@orga.com", account_type=AccountType.CUSTOMER)
    cust_b = _create_user(factory, settings, email="b@orgb.com", account_type=AccountType.CUSTOMER)

    with factory() as session:
        org_a = create_organization(session, OrganizationCreateInput(name="Org A", slug="org-a"))
        org_b = create_organization(session, OrganizationCreateInput(name="Org B", slug="org-b"))
        mem_a = create_organization_membership(
            session,
            MembershipCreateInput(
                organization_id=org_a.id,
                user_id=cust_a.id,
                role_key=RoleKey.CUSTOMER_USER,
                status=MembershipStatus.ACTIVE,
            ),
        )
        mem_b = create_organization_membership(
            session,
            MembershipCreateInput(
                organization_id=org_b.id,
                user_id=cust_b.id,
                role_key=RoleKey.CUSTOMER_USER,
                status=MembershipStatus.ACTIVE,
            ),
        )
        session.commit()

    _login(client, "a@orga.com")

    # Customer A accesses Org A cleanly
    ok_resp = client.get(f"/_test/tenants/{org_a.id}/memberships")
    assert ok_resp.status_code == 200
    assert ok_resp.json()["count"] == 1
    assert ok_resp.json()["access_kind"] == TenantAccessKind.CUSTOMER_MEMBERSHIP.value
    assert get_current_tenant_context() is None

    # Customer A cannot read Org B via endpoint or cross-tenant ID
    assert client.get(f"/_test/tenants/{org_b.id}/memberships").status_code == 403
    assert client.post(f"/_test/tenants/{org_b.id}/tickets").status_code == 403
    cross_lookup = client.get(f"/_test/tenants/{org_a.id}/memberships/{mem_b.id}")
    assert cross_lookup.status_code == 200
    assert cross_lookup.json()["found"] == "false"

    # Repository explicitly rejects missing TenantContext
    with factory() as session:
        with pytest.raises(DomainValidationError):
            MembershipRepository.require_tenant_id(None)

        # Direct repository scoping isolates Org A vs Org B
        ctx_a = TenantContext(
            organization_id=org_a.id,
            actor_user_id=cust_a.id,
            actor_account_type=AccountType.CUSTOMER,
            access_kind=TenantAccessKind.CUSTOMER_MEMBERSHIP,
            effective_role_key=RoleKey.CUSTOMER_USER,
            permissions=frozenset({"customer.tickets.read"}),
            membership_id=mem_a.id,
        )
        assert MembershipRepository(session).get_by_id_for_tenant(ctx_a, mem_b.id) is None
        assert MembershipRepository(session).get_by_id_for_tenant(ctx_a, mem_a.id) is not None

    # Suspending Org A immediately blocks Customer A
    with factory() as session:
        db_org_a = session.get(Organization, org_a.id)
        assert db_org_a is not None
        db_org_a.status = OrganizationStatus.SUSPENDED.value
        session.commit()
    assert client.get(f"/_test/tenants/{org_a.id}/memberships").status_code == 403


def test_internal_pse_requires_explicit_grant_and_respects_revocation_and_expiry(
    tenant_env: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, factory, settings = tenant_env
    admin = _create_user(
        factory,
        settings,
        email="padmin@nexttrace.io",
        account_type=AccountType.INTERNAL,
        global_role=RoleKey.PLATFORM_ADMIN,
    )
    pse = _create_user(
        factory,
        settings,
        email="pse@nexttrace.io",
        account_type=AccountType.INTERNAL,
        global_role=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )
    pse_other = _create_user(
        factory,
        settings,
        email="pse2@nexttrace.io",
        account_type=AccountType.INTERNAL,
        global_role=RoleKey.PRODUCT_SUPPORT_ENGINEER,
    )
    cust = _create_user(
        factory,
        settings,
        email="cust@org.com",
        account_type=AccountType.CUSTOMER,
    )

    with factory() as session:
        org_a = create_organization(
            session, OrganizationCreateInput(name="Client A", slug="client-a")
        )
        org_b = create_organization(
            session, OrganizationCreateInput(name="Client B", slug="client-b")
        )
        session.commit()

    # Neither Platform Admin nor PSE has implicit access without an explicit grant
    _login(client, "padmin@nexttrace.io")
    assert client.get(f"/_test/tenants/{org_a.id}/memberships").status_code == 403

    _login(client, "pse@nexttrace.io")
    assert client.get(f"/_test/tenants/{org_a.id}/memberships").status_code == 403
    assert client.post(f"/_test/tenants/{org_a.id}/support-inspect").status_code == 403

    # Self-grant and unauthorized-engineer grant are rejected
    with factory() as session:
        with pytest.raises(RoleScopeViolationError):
            grant_internal_support_access(
                session,
                organization_id=org_a.id,
                target_user_id=pse.id,
                granted_by_user_id=pse.id,
                reason="self-assign attempt",
                expires_at=utc_now() + timedelta(hours=2),
            )
        with pytest.raises(RoleScopeViolationError):
            grant_internal_support_access(
                session,
                organization_id=org_a.id,
                target_user_id=pse_other.id,
                granted_by_user_id=pse.id,
                reason="unauthorized peer grant",
                expires_at=utc_now() + timedelta(hours=2),
            )
        with pytest.raises(RoleScopeViolationError):
            grant_internal_support_access(
                session,
                organization_id=org_a.id,
                target_user_id=cust.id,
                granted_by_user_id=admin.id,
                reason="cannot grant to customer",
                expires_at=utc_now() + timedelta(hours=2),
            )

        # Authorized Platform Admin grants PSE access strictly to Org A
        grant = grant_internal_support_access(
            session,
            organization_id=org_a.id,
            target_user_id=pse.id,
            granted_by_user_id=admin.id,
            reason="Investigating INC-1001",
            expires_at=utc_now() + timedelta(hours=2),
        )
        session.commit()
        grant_id = grant.id

    # PSE can now inspect Org A, but still CANNOT access Org B
    ok_a = client.post(f"/_test/tenants/{org_a.id}/support-inspect")
    assert ok_a.status_code == 200
    assert ok_a.json()["access_kind"] == TenantAccessKind.INTERNAL_SUPPORT_GRANT.value
    assert client.post(f"/_test/tenants/{org_b.id}/support-inspect").status_code == 403

    # Revoking the grant immediately blocks PSE access and records audit event
    with factory() as session:
        revoke_internal_support_access(
            session,
            grant_id=grant_id,
            revoked_by_user_id=admin.id,
        )
        session.commit()

        events = list(
            session.scalars(
                select(AuthAuditEvent).where(AuthAuditEvent.user_id == pse.id)
            ).all()
        )
        event_types = {e.event_type for e in events}
        assert AuthEventType.SUPPORT_ACCESS_GRANTED.value in event_types
        assert AuthEventType.SUPPORT_ACCESS_REVOKED.value in event_types

    assert client.post(f"/_test/tenants/{org_a.id}/support-inspect").status_code == 403

    # Expired grant is also denied
    with factory() as session:
        expired = grant_internal_support_access(
            session,
            organization_id=org_a.id,
            target_user_id=pse.id,
            granted_by_user_id=admin.id,
            reason="Short window",
            expires_at=utc_now() + timedelta(seconds=60),
        )
        expired.expires_at = utc_now() - timedelta(seconds=1)
        session.commit()
    assert client.post(f"/_test/tenants/{org_a.id}/support-inspect").status_code == 403


def test_concurrent_async_tasks_do_not_leak_tenant_context() -> None:
    async def _run_concurrent() -> list[tuple[uuid.UUID, uuid.UUID | None]]:
        org_1 = uuid.uuid4()
        org_2 = uuid.uuid4()
        user_1 = uuid.uuid4()
        user_2 = uuid.uuid4()

        async def _worker(
            org_id: uuid.UUID,
            user_id: uuid.UUID,
            delay: float,
        ) -> tuple[uuid.UUID, uuid.UUID | None]:
            ctx = TenantContext(
                organization_id=org_id,
                actor_user_id=user_id,
                actor_account_type=AccountType.CUSTOMER,
                access_kind=TenantAccessKind.CUSTOMER_MEMBERSHIP,
                effective_role_key=RoleKey.CUSTOMER_USER,
                permissions=frozenset({"customer.tickets.read"}),
            )
            bind_tenant_context(ctx)
            try:
                await asyncio.sleep(delay)
                observed = get_current_tenant_context()
                return org_id, observed.organization_id if observed else None
            finally:
                bind_tenant_context(None)

        return await asyncio.gather(
            _worker(org_1, user_1, 0.02),
            _worker(org_2, user_2, 0.01),
            _worker(org_1, user_1, 0.015),
        )

    results = asyncio.run(_run_concurrent())
    for expected_org, observed_org in results:
        assert observed_org == expected_org
    assert get_current_tenant_context() is None
