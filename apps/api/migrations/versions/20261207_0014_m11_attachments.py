"""M11 secure file attachments and attachment audit events with tenant RLS.

Revision ID: 20261207_0014
Revises: 20261205_0013
Create Date: 2026-12-07 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0014"
down_revision: str | Sequence[str] | None = "20261205_0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RLS_TABLES = ("file_attachments", "attachment_audit_events")


def upgrade() -> None:
    """Create file_attachments and attachment_audit_events tables with FORCE RLS."""
    op.create_table(
        "file_attachments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_id", sa.Uuid(), nullable=True),
        sa.Column("visibility", sa.String(length=32), nullable=False),
        sa.Column("display_filename", sa.String(length=255), nullable=False),
        sa.Column("object_key", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=128), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256_checksum", sa.String(length=64), nullable=False),
        sa.Column("uploaded_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("storage_provider", sa.String(length=24), nullable=False),
        sa.Column("scan_status", sa.String(length=24), nullable=False),
        sa.Column("availability_status", sa.String(length=24), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "visibility IN ('customer_visible', 'internal_only')",
            name="ck_file_attachments_visibility_valid",
        ),
        sa.CheckConstraint(
            "scan_status IN ('not_scanned', 'pending_scan', 'clean', 'quarantined', 'rejected')",
            name="ck_file_attachments_scan_status_valid",
        ),
        sa.CheckConstraint(
            "availability_status IN ('available', 'deleted', 'quarantined')",
            name="ck_file_attachments_availability_status_valid",
        ),
        sa.CheckConstraint(
            "storage_provider IN ('local', 's3')",
            name="ck_file_attachments_storage_provider_valid",
        ),
        sa.CheckConstraint("size_bytes > 0", name="ck_file_attachments_size_bytes_positive"),
        sa.CheckConstraint(
            "(visibility = 'customer_visible' AND evidence_id IS NULL) "
            "OR (visibility = 'internal_only' AND evidence_id IS NOT NULL)",
            name="ck_file_attachments_parent_context_consistent",
        ),
        sa.ForeignKeyConstraint(
            ["deleted_by_user_id"],
            ["users.id"],
            name="fk_file_attachments_deleted_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"],
            ["investigation_evidence.id"],
            name="fk_file_attachments_evidence_id_investigation_evidence",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_file_attachments_organization_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name="fk_file_attachments_ticket_id_tickets",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_user_id"],
            ["users.id"],
            name="fk_file_attachments_uploaded_by_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_file_attachments"),
        sa.UniqueConstraint("object_key", name="uq_file_attachments_object_key"),
    )
    op.create_index(
        "ix_file_attachments_org_ticket",
        "file_attachments",
        ["organization_id", "ticket_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_file_attachments_org_evidence",
        "file_attachments",
        ["organization_id", "evidence_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "attachment_audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("attachment_id", sa.Uuid(), nullable=True),
        sa.Column("ticket_id", sa.Uuid(), nullable=True),
        sa.Column("evidence_id", sa.Uuid(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("details_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('uploaded', 'rejected', 'downloaded', "
            "'deleted', 'quarantined', 'scan_updated')",
            name="ck_attachment_audit_events_event_type_valid",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name="fk_attachment_audit_events_actor_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["attachment_id"],
            ["file_attachments.id"],
            name="fk_attachment_audit_events_attachment_id_file_attachments",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"],
            ["investigation_evidence.id"],
            name="fk_attachment_audit_events_evidence_id_investigation_evidence",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_attachment_audit_events_organization_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name="fk_attachment_audit_events_ticket_id_tickets",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_attachment_audit_events"),
    )
    op.create_index(
        "ix_attachment_audit_events_org_ticket_created",
        "attachment_audit_events",
        ["organization_id", "ticket_id", "created_at"],
        unique=False,
    )

    for table_name in _RLS_TABLES:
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
    """Drop attachment RLS policies, audit table, and file_attachments table."""
    for table_name in reversed(_RLS_TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table_name} ON {table_name};")
        op.execute(f"ALTER TABLE {table_name} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table_name} DISABLE ROW LEVEL SECURITY;")

    op.drop_index(
        "ix_attachment_audit_events_org_ticket_created",
        table_name="attachment_audit_events",
    )
    op.drop_table("attachment_audit_events")
    op.drop_index("ix_file_attachments_org_evidence", table_name="file_attachments")
    op.drop_index("ix_file_attachments_org_ticket", table_name="file_attachments")
    op.drop_table("file_attachments")
