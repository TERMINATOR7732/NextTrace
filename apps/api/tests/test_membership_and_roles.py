"""Unit tests for memberships, role/permission catalog, and tenant-scope invariants."""

import uuid
from collections.abc import Iterator

import app.models  # noqa: F401
import pytest
from app.core.domain_errors import ConflictError, NotFoundError, RoleScopeViolationError
from app.database.base import Base
from app.models.enums import (
    AccountStatus,
    AccountType,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
    RoleScope,
)
from app.models.membership import OrganizationMembership
from app.models.organization import Organization
from app.models.role import RolePermission
from app.models.user import User
from app.repositories.identity import UserRepository
from app.repositories.membership import MembershipRepository
from app.repositories.role_catalog import RoleCatalogRepository
from app.schemas.authorization import GlobalRoleAssignmentInput
from app.schemas.identity import UserCreateInput
from app.schemas.membership import MembershipCreateInput
from app.schemas.organization import OrganizationCreateInput
from app.services.identity import assign_global_internal_role, create_user
from app.services.membership import create_organization_membership
from app.services.organization import create_organization
from app.services.role_catalog import seed_role_and_permission_catalog
from app.services.validators import is_effective_membership, is_membership_active
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker


@pytest.fixture
def seeded_session() -> Iterator[Session]:
    """Provide an isolated SQLite session with schema and seeded role/permission catalog."""
    engine: Engine = create_engine("sqlite+pysqlite:///:memory:", future=True)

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
        yield session
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_role_and_permission_catalog_seeded_idempotently(seeded_session: Session) -> None:
    catalog = RoleCatalogRepository(seeded_session)
    roles = catalog.list_roles()
    permissions = catalog.list_permissions()

    assert len(roles) == 5
    assert len(permissions) == 30
    assert {r.key for r in roles} == {r.value for r in RoleKey}

    # Re-seeding must not create duplicates
    second_run = seed_role_and_permission_catalog(seeded_session)
    assert second_run == {
        "permissions_inserted": 0,
        "roles_inserted": 0,
        "links_inserted": 0,
    }

    # Customer roles only carry customer.* permissions
    cust_admin = catalog.get_role_by_key(RoleKey.CUSTOMER_ADMIN.value)
    assert cust_admin is not None
    assert cust_admin.scope == RoleScope.ORGANIZATION.value
    cust_perms = {p.key for p in catalog.list_permissions_for_role(cust_admin.id)}
    assert cust_perms == {
        "customer.tickets.create",
        "customer.tickets.read",
        "customer.members.manage",
        "customer.knowledge.read",
    }

    # Custom administrator role-permission links are preserved across re-seed
    pse_role = catalog.get_role_by_key(RoleKey.PRODUCT_SUPPORT_ENGINEER.value)
    analytics_perm = catalog.get_permission_by_key("support.analytics.read")
    assert pse_role is not None and analytics_perm is not None
    seeded_session.add(RolePermission(role_id=pse_role.id, permission_id=analytics_perm.id))
    seeded_session.flush()
    seed_role_and_permission_catalog(seeded_session)
    pse_perm_keys = {p.key for p in catalog.list_permissions_for_role(pse_role.id)}
    assert "support.analytics.read" in pse_perm_keys


def test_global_internal_role_assignment_and_scope_enforcement(seeded_session: Session) -> None:
    internal_user = create_user(
        seeded_session,
        UserCreateInput(
            email="pse@nexttrace.io",
            display_name="Internal PSE",
            account_type=AccountType.INTERNAL,
        ),
    )
    customer_user = create_user(
        seeded_session,
        UserCreateInput(
            email="buyer@acme.com",
            display_name="Customer Buyer",
            account_type=AccountType.CUSTOMER,
        ),
    )

    assignment = assign_global_internal_role(
        seeded_session,
        GlobalRoleAssignmentInput(
            user_id=internal_user.id,
            role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
        ),
    )
    assert assignment.user_id == internal_user.id

    # Duplicate global role assignment rejected
    with pytest.raises(ConflictError):
        assign_global_internal_role(
            seeded_session,
            GlobalRoleAssignmentInput(
                user_id=internal_user.id,
                role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
            ),
        )

    # Customer account cannot receive internal global role
    with pytest.raises(RoleScopeViolationError):
        assign_global_internal_role(
            seeded_session,
            GlobalRoleAssignmentInput(
                user_id=customer_user.id,
                role_key=RoleKey.PLATFORM_ADMIN,
            ),
        )

    # Organization-scoped role cannot be assigned globally
    with pytest.raises(RoleScopeViolationError):
        assign_global_internal_role(
            seeded_session,
            GlobalRoleAssignmentInput(
                user_id=internal_user.id,
                role_key=RoleKey.CUSTOMER_ADMIN,
            ),
        )


def test_organization_membership_lifecycle_and_multi_org_support(seeded_session: Session) -> None:
    org_a = create_organization(
        seeded_session,
        OrganizationCreateInput(name="Acme Alpha", slug="acme-alpha"),
    )
    org_b = create_organization(
        seeded_session,
        OrganizationCreateInput(name="Beta Systems", slug="beta-systems"),
    )
    customer = create_user(
        seeded_session,
        UserCreateInput(
            email="multi@client.com",
            display_name="Multi Org User",
            account_type=AccountType.CUSTOMER,
        ),
    )
    internal_user = create_user(
        seeded_session,
        UserCreateInput(
            email="staff@nexttrace.io",
            display_name="Staff User",
            account_type=AccountType.INTERNAL,
        ),
    )

    mem_a = create_organization_membership(
        seeded_session,
        MembershipCreateInput(
            organization_id=org_a.id,
            user_id=customer.id,
            role_key=RoleKey.CUSTOMER_ADMIN,
            status=MembershipStatus.ACTIVE,
        ),
    )
    mem_b = create_organization_membership(
        seeded_session,
        MembershipCreateInput(
            organization_id=org_b.id,
            user_id=customer.id,
            role_key=RoleKey.CUSTOMER_USER,
            status=MembershipStatus.INVITED,
        ),
    )
    assert mem_a.organization_id == org_a.id
    assert mem_b.organization_id == org_b.id

    # Duplicate membership in same org rejected
    with pytest.raises(ConflictError):
        create_organization_membership(
            seeded_session,
            MembershipCreateInput(
                organization_id=org_a.id,
                user_id=customer.id,
                role_key=RoleKey.CUSTOMER_USER,
            ),
        )

    # Missing org or user rejected
    with pytest.raises(NotFoundError):
        create_organization_membership(
            seeded_session,
            MembershipCreateInput(
                organization_id=uuid.uuid4(),
                user_id=customer.id,
                role_key=RoleKey.CUSTOMER_USER,
            ),
        )
    with pytest.raises(NotFoundError):
        create_organization_membership(
            seeded_session,
            MembershipCreateInput(
                organization_id=org_a.id,
                user_id=uuid.uuid4(),
                role_key=RoleKey.CUSTOMER_USER,
            ),
        )

    # Internal account cannot hold customer membership role
    with pytest.raises(RoleScopeViolationError):
        create_organization_membership(
            seeded_session,
            MembershipCreateInput(
                organization_id=org_a.id,
                user_id=internal_user.id,
                role_key=RoleKey.CUSTOMER_USER,
            ),
        )

    # Global internal role cannot be assigned through customer membership
    customer_two = create_user(
        seeded_session,
        UserCreateInput(
            email="other@client.com",
            display_name="Other Customer",
            account_type=AccountType.CUSTOMER,
        ),
    )
    with pytest.raises(RoleScopeViolationError):
        create_organization_membership(
            seeded_session,
            MembershipCreateInput(
                organization_id=org_a.id,
                user_id=customer_two.id,
                role_key=RoleKey.SUPPORT_MANAGER,
            ),
        )

    # Cross-organization membership lookup is strictly scoped
    repo = MembershipRepository(seeded_session)
    assert repo.get_by_id_in_organization(organization_id=org_b.id, membership_id=mem_a.id) is None
    assert (
        repo.get_by_id_in_organization(organization_id=org_a.id, membership_id=mem_a.id)
        is not None
    )
    assert len(repo.list_for_user(customer.id)) == 2
    assert len(UserRepository(seeded_session).list_global_roles(internal_user.id)) == 0


def test_effective_membership_requires_active_user_org_and_membership() -> None:
    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    role_id = uuid.uuid4()

    user = User(
        id=user_id,
        email="u@example.com",
        display_name="U",
        account_type=AccountType.CUSTOMER.value,
        status=AccountStatus.ACTIVE.value,
    )
    org = Organization(
        id=org_id,
        name="Org",
        slug="org-one",
        status=OrganizationStatus.ACTIVE.value,
    )
    mem = OrganizationMembership(
        id=uuid.uuid4(),
        organization_id=org_id,
        user_id=user_id,
        role_id=role_id,
        status=MembershipStatus.ACTIVE.value,
    )
    assert is_effective_membership(user, org, mem) is True

    # Removed/suspended/invited membership is not active
    mem.status = MembershipStatus.REMOVED.value
    assert is_membership_active(mem) is False
    assert is_effective_membership(user, org, mem) is False

    # Suspended organization invalidates effective membership
    mem.status = MembershipStatus.ACTIVE.value
    org.status = OrganizationStatus.SUSPENDED.value
    assert is_effective_membership(user, org, mem) is False

    # Suspended user invalidates effective membership
    org.status = OrganizationStatus.ACTIVE.value
    user.status = AccountStatus.SUSPENDED.value
    assert is_effective_membership(user, org, mem) is False
