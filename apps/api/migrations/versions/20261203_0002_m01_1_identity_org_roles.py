"""M01.1 identity, organization, membership, and RBAC catalog tables.

Revision ID: 20261203_0002
Revises: 20261203_0001
Create Date: 2026-12-03 18:40:00
"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op
from app.services.role_catalog import (
    PERMISSION_CATALOG,
    ROLE_CATALOG,
    deterministic_permission_id,
    deterministic_role_id,
)
from sqlalchemy.dialects import postgresql

revision: str = "20261203_0002"
down_revision: str | Sequence[str] | None = "20261203_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create identity, organization, membership, and role/permission catalog tables."""
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("account_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("account_type IN ('internal', 'customer')", name="account_type_valid"),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'disabled')",
            name="status_valid",
        ),
        sa.CheckConstraint("email = lower(email)", name="email_lowercase"),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index(
        "ix_users_account_type_status",
        "users",
        ["account_type", "status"],
        unique=False,
    )

    op.create_table(
        "organizations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'disabled')",
            name="status_valid",
        ),
        sa.CheckConstraint("slug = lower(slug)", name="slug_lowercase"),
        sa.PrimaryKeyConstraint("id", name="pk_organizations"),
        sa.UniqueConstraint("slug", name="uq_organizations_slug"),
    )
    op.create_index("ix_organizations_status", "organizations", ["status"], unique=False)

    op.create_table(
        "permissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("domain", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_permissions"),
        sa.UniqueConstraint("key", name="uq_permissions_key"),
    )
    op.create_index("ix_permissions_domain", "permissions", ["domain"], unique=False)

    op.create_table(
        "roles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "scope IN ('global_internal', 'organization')",
            name="scope_valid",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_roles"),
        sa.UniqueConstraint("key", name="uq_roles_key"),
    )
    op.create_index("ix_roles_scope", "roles", ["scope"], unique=False)

    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("permission_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["permission_id"],
            ["permissions.id"],
            name="fk_role_permissions_permission_id_permissions",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name="fk_role_permissions_role_id_roles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("role_id", "permission_id", name="pk_role_permissions"),
    )

    op.create_table(
        "user_global_roles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("assigned_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["assigned_by_user_id"],
            ["users.id"],
            name="fk_user_global_roles_assigned_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name="fk_user_global_roles_role_id_roles",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_user_global_roles_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_global_roles"),
        sa.UniqueConstraint("user_id", "role_id", name="uq_user_global_roles_user_id_role_id"),
    )
    op.create_index("ix_user_global_roles_role_id", "user_global_roles", ["role_id"], unique=False)
    op.create_index("ix_user_global_roles_user_id", "user_global_roles", ["user_id"], unique=False)

    op.create_table(
        "organization_memberships",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('invited', 'active', 'suspended', 'removed')",
            name="status_valid",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_organization_memberships_organization_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name="fk_organization_memberships_role_id_roles",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_organization_memberships_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_organization_memberships"),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_org_memberships_org_user"),
    )
    op.create_index(
        "ix_org_memberships_org_status",
        "organization_memberships",
        ["organization_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_org_memberships_role_id",
        "organization_memberships",
        ["role_id"],
        unique=False,
    )
    op.create_index(
        "ix_org_memberships_user_status",
        "organization_memberships",
        ["user_id", "status"],
        unique=False,
    )

    _seed_catalog()


def _seed_catalog() -> None:
    """Seed the deterministic baseline roles, permissions, and role-permission links."""
    now = datetime(2026, 12, 3, 0, 0, 0, tzinfo=UTC)

    permissions_table = sa.table(
        "permissions",
        sa.column("id", sa.Uuid()),
        sa.column("key", sa.String()),
        sa.column("domain", sa.String()),
        sa.column("description", sa.String()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    roles_table = sa.table(
        "roles",
        sa.column("id", sa.Uuid()),
        sa.column("key", sa.String()),
        sa.column("name", sa.String()),
        sa.column("description", sa.String()),
        sa.column("scope", sa.String()),
        sa.column("is_system", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    role_permissions_table = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Uuid()),
        sa.column("permission_id", sa.Uuid()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )

    for perm in PERMISSION_CATALOG:
        stmt = (
            postgresql.insert(permissions_table)
            .values(
                id=deterministic_permission_id(perm.key),
                key=perm.key,
                domain=perm.domain,
                description=perm.description,
                created_at=now,
            )
            .on_conflict_do_nothing(index_elements=["key"])
        )
        op.execute(stmt)

    for role in ROLE_CATALOG:
        stmt = (
            postgresql.insert(roles_table)
            .values(
                id=deterministic_role_id(role.key.value),
                key=role.key.value,
                name=role.name,
                description=role.description,
                scope=role.scope.value,
                is_system=True,
                created_at=now,
            )
            .on_conflict_do_nothing(index_elements=["key"])
        )
        op.execute(stmt)

        for perm_key in role.permissions:
            link_stmt = (
                postgresql.insert(role_permissions_table)
                .values(
                    role_id=deterministic_role_id(role.key.value),
                    permission_id=deterministic_permission_id(perm_key),
                    created_at=now,
                )
                .on_conflict_do_nothing(index_elements=["role_id", "permission_id"])
            )
            op.execute(link_stmt)


def downgrade() -> None:
    """Drop M01.1 identity, organization, membership, and role/permission catalog tables."""
    op.drop_index("ix_org_memberships_user_status", table_name="organization_memberships")
    op.drop_index("ix_org_memberships_role_id", table_name="organization_memberships")
    op.drop_index("ix_org_memberships_org_status", table_name="organization_memberships")
    op.drop_table("organization_memberships")

    op.drop_index("ix_user_global_roles_user_id", table_name="user_global_roles")
    op.drop_index("ix_user_global_roles_role_id", table_name="user_global_roles")
    op.drop_table("user_global_roles")

    op.drop_table("role_permissions")

    op.drop_index("ix_roles_scope", table_name="roles")
    op.drop_table("roles")

    op.drop_index("ix_permissions_domain", table_name="permissions")
    op.drop_table("permissions")

    op.drop_index("ix_organizations_status", table_name="organizations")
    op.drop_table("organizations")

    op.drop_index("ix_users_account_type_status", table_name="users")
    op.drop_table("users")
