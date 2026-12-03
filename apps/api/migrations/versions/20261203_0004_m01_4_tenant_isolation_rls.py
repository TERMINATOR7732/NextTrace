"""M01.4 internal support grants and PostgreSQL Row-Level Security policies.

Revision ID: 20261203_0004
Revises: 20261203_0003
Create Date: 2026-12-03 19:55:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261203_0004"
down_revision: str | Sequence[str] | None = "20261203_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create organization_support_grants and enable FORCE RLS on tenant-scoped tables."""
    op.create_table(
        "organization_support_grants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("granted_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.String(length=256), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("granted_by_user_id <> user_id", name="no_self_grant"),
        sa.ForeignKeyConstraint(
            ["granted_by_user_id"],
            ["users.id"],
            name="fk_organization_support_grants_granted_by_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_organization_support_grants_organization_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by_user_id"],
            ["users.id"],
            name="fk_organization_support_grants_revoked_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_organization_support_grants_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_organization_support_grants"),
    )
    op.create_index(
        "ix_org_support_grants_org_user_expires",
        "organization_support_grants",
        ["organization_id", "user_id", "expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_org_support_grants_user_id",
        "organization_support_grants",
        ["user_id"],
        unique=False,
    )

    for table_name in ("organization_memberships", "organization_support_grants"):
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation_{table_name}
            ON {table_name}
            USING (
                NULLIF(current_setting('app.current_organization_id', true), '') IS NOT NULL
                AND organization_id = NULLIF(
                    current_setting('app.current_organization_id', true), ''
                )::uuid
            )
            WITH CHECK (
                NULLIF(current_setting('app.current_organization_id', true), '') IS NOT NULL
                AND organization_id = NULLIF(
                    current_setting('app.current_organization_id', true), ''
                )::uuid
            );
            """
        )


def downgrade() -> None:
    """Drop RLS policies and organization_support_grants table."""
    for table_name in ("organization_support_grants", "organization_memberships"):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table_name} ON {table_name};")
        op.execute(f"ALTER TABLE {table_name} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table_name} DISABLE ROW LEVEL SECURITY;")

    op.drop_index("ix_org_support_grants_user_id", table_name="organization_support_grants")
    op.drop_index(
        "ix_org_support_grants_org_user_expires",
        table_name="organization_support_grants",
    )
    op.drop_table("organization_support_grants")
