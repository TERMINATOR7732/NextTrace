"""M06 diagnostic agent registry, enrollment codes, and job protocol tables with RLS.

Revision ID: 20261204_0009
Revises: 20261204_0008
Create Date: 2026-12-04 14:52:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261204_0009"
down_revision: str | Sequence[str] | None = "20261204_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create agent_enrollment_codes, diagnostic_agent_devices, and diagnostic_agent_jobs."""
    op.create_table(
        "agent_enrollment_codes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.String(length=128), nullable=False),
        sa.Column("device_name_hint", sa.String(length=120), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_by_device_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name="fk_agent_enrollment_codes_created_by_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_agent_enrollment_codes"),
        sa.UniqueConstraint("code_hash", name="uq_agent_enrollment_codes_code_hash"),
    )
    op.create_index(
        "ix_agent_enrollment_codes_creator",
        "agent_enrollment_codes",
        ["created_by_user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_agent_enrollment_codes_expires_at",
        "agent_enrollment_codes",
        ["expires_at"],
        unique=False,
    )

    op.create_table(
        "diagnostic_agent_devices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("device_name", sa.String(length=120), nullable=False),
        sa.Column("credential_hash", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("agent_version", sa.String(length=40), nullable=False),
        sa.Column("os_family", sa.String(length=40), nullable=False),
        sa.Column("os_version", sa.String(length=120), nullable=False),
        sa.Column("capabilities_json", sa.JSON(), nullable=False),
        sa.Column("health_status", sa.String(length=32), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('active', 'revoked')", name="status_valid"),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            name="fk_diagnostic_agent_devices_owner_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by_user_id"],
            ["users.id"],
            name="fk_diagnostic_agent_devices_revoked_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_diagnostic_agent_devices"),
        sa.UniqueConstraint("credential_hash", name="uq_diagnostic_agent_devices_credential_hash"),
    )
    op.create_index(
        "ix_agent_devices_owner_status",
        "diagnostic_agent_devices",
        ["owner_user_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_agent_devices_status_last_seen",
        "diagnostic_agent_devices",
        ["status", "last_seen_at"],
        unique=False,
    )

    op.create_table(
        "diagnostic_agent_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("issued_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("capability_id", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("protocol_version", sa.String(length=16), nullable=False),
        sa.Column("correlation_id", sa.String(length=64), nullable=False),
        sa.Column("nonce", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'delivered', 'expired', 'rejected')",
            name="status_valid",
        ),
        sa.ForeignKeyConstraint(
            ["device_id"],
            ["diagnostic_agent_devices.id"],
            name="fk_diagnostic_agent_jobs_device_id_diagnostic_agent_devices",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["issued_by_user_id"],
            ["users.id"],
            name="fk_diagnostic_agent_jobs_issued_by_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_diagnostic_agent_jobs_organization_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name="fk_diagnostic_agent_jobs_ticket_id_tickets",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_diagnostic_agent_jobs"),
        sa.UniqueConstraint("nonce", name="uq_diagnostic_agent_jobs_nonce"),
    )
    op.create_index(
        "ix_agent_jobs_org_ticket",
        "diagnostic_agent_jobs",
        ["organization_id", "ticket_id"],
        unique=False,
    )
    op.create_index(
        "ix_agent_jobs_device_status_expires",
        "diagnostic_agent_jobs",
        ["device_id", "status", "expires_at"],
        unique=False,
    )

    op.execute("ALTER TABLE diagnostic_agent_jobs ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE diagnostic_agent_jobs FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY tenant_isolation_diagnostic_agent_jobs
        ON diagnostic_agent_jobs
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
    """Drop M06 RLS policy and diagnostic agent tables."""
    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_diagnostic_agent_jobs "
        "ON diagnostic_agent_jobs;"
    )
    op.execute("ALTER TABLE diagnostic_agent_jobs NO FORCE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE diagnostic_agent_jobs DISABLE ROW LEVEL SECURITY;")

    op.drop_index("ix_agent_jobs_device_status_expires", table_name="diagnostic_agent_jobs")
    op.drop_index("ix_agent_jobs_org_ticket", table_name="diagnostic_agent_jobs")
    op.drop_table("diagnostic_agent_jobs")

    op.drop_index("ix_agent_devices_status_last_seen", table_name="diagnostic_agent_devices")
    op.drop_index("ix_agent_devices_owner_status", table_name="diagnostic_agent_devices")
    op.drop_table("diagnostic_agent_devices")

    op.drop_index("ix_agent_enrollment_codes_expires_at", table_name="agent_enrollment_codes")
    op.drop_index("ix_agent_enrollment_codes_creator", table_name="agent_enrollment_codes")
    op.drop_table("agent_enrollment_codes")
