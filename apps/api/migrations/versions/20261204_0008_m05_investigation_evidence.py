"""M05 investigation evidence table, activity event types, and RLS policies.

Revision ID: 20261204_0008
Revises: 20261204_0007
Create Date: 2026-12-04 14:16:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261204_0008"
down_revision: str | Sequence[str] | None = "20261204_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create investigation_evidence with FORCE RLS and extend activity event types."""
    op.drop_constraint(
        op.f("ck_ticket_activity_events_event_type_valid"),
        "ticket_activity_events",
        type_="check",
    )
    op.create_check_constraint(
        "event_type_valid",
        "ticket_activity_events",
        "event_type IN ("
        "'ticket_created', 'ticket_assigned', 'ticket_reassigned', "
        "'status_changed', 'priority_changed', 'internal_note_added', "
        "'customer_reply_added', 'ticket_resolved', 'ticket_reopened', "
        "'ticket_closed', 'evidence_added', 'evidence_updated'"
        ")",
    )

    op.create_table(
        "investigation_evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("classification", sa.String(length=32), nullable=False),
        sa.Column("visibility", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.String(length=2000), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("source_reference", sa.String(length=256), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "category IN ("
            "'observation', 'error_message', 'configuration_detail', 'api_summary', "
            "'log_excerpt', 'reproduction_step', 'environment_detail', 'external_reference'"
            ")",
            name="category_valid",
        ),
        sa.CheckConstraint(
            "classification IN ('relevant', 'inconclusive', 'needs_follow_up')",
            name="classification_valid",
        ),
        sa.CheckConstraint("visibility IN ('internal_only')", name="visibility_valid"),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name="fk_investigation_evidence_created_by_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_investigation_evidence_organization_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name="fk_investigation_evidence_ticket_id_tickets",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["users.id"],
            name="fk_investigation_evidence_updated_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_investigation_evidence"),
    )
    op.create_index(
        "ix_investigation_evidence_org_ticket_created",
        "investigation_evidence",
        ["organization_id", "ticket_id", "created_at"],
        unique=False,
    )

    op.execute("ALTER TABLE investigation_evidence ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE investigation_evidence FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY tenant_isolation_investigation_evidence
        ON investigation_evidence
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
    """Drop investigation_evidence RLS policy, table, and restore M03 activity types."""
    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_investigation_evidence "
        "ON investigation_evidence;"
    )
    op.execute("ALTER TABLE investigation_evidence NO FORCE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE investigation_evidence DISABLE ROW LEVEL SECURITY;")

    op.drop_index(
        "ix_investigation_evidence_org_ticket_created",
        table_name="investigation_evidence",
    )
    op.drop_table("investigation_evidence")

    op.drop_constraint(
        op.f("ck_ticket_activity_events_event_type_valid"),
        "ticket_activity_events",
        type_="check",
    )
    op.create_check_constraint(
        "event_type_valid",
        "ticket_activity_events",
        "event_type IN ("
        "'ticket_created', 'ticket_assigned', 'ticket_reassigned', "
        "'status_changed', 'priority_changed', 'internal_note_added', "
        "'customer_reply_added', 'ticket_resolved', 'ticket_reopened', 'ticket_closed'"
        ")",
    )
