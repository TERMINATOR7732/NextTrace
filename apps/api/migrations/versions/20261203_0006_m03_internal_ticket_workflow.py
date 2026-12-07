"""M03 internal ticket workflow: priority, messages, activity timeline, and RLS policies.

Revision ID: 20261203_0006
Revises: 20261203_0005
Create Date: 2026-12-03 20:26:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261203_0006"
down_revision: str | Sequence[str] | None = "20261203_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add tickets.priority, ticket_messages, ticket_activity_events, and FORCE RLS."""
    op.add_column(
        "tickets",
        sa.Column(
            "priority",
            sa.String(length=32),
            nullable=False,
            server_default="normal",
        ),
    )
    op.create_check_constraint(
        "priority_valid",
        "tickets",
        "priority IN ('low', 'normal', 'high', 'urgent')",
    )
    op.create_index(
        "ix_tickets_org_priority_created_at",
        "tickets",
        ["organization_id", "priority", "created_at"],
        unique=False,
    )

    op.create_table(
        "ticket_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("author_user_id", sa.Uuid(), nullable=False),
        sa.Column("visibility", sa.String(length=32), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "visibility IN ('internal_note', 'customer_reply')",
            name="visibility_valid",
        ),
        sa.ForeignKeyConstraint(
            ["author_user_id"],
            ["users.id"],
            name="fk_ticket_messages_author_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_ticket_messages_organization_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name="fk_ticket_messages_ticket_id_tickets",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_ticket_messages"),
    )
    op.create_index(
        "ix_ticket_messages_org_ticket_created",
        "ticket_messages",
        ["organization_id", "ticket_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "ticket_activity_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("visibility", sa.String(length=32), nullable=False),
        sa.Column("summary", sa.String(length=256), nullable=False),
        sa.Column("previous_value", sa.String(length=120), nullable=True),
        sa.Column("new_value", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_type IN ("
            "'ticket_created', 'ticket_assigned', 'ticket_reassigned', "
            "'status_changed', 'priority_changed', 'internal_note_added', "
            "'customer_reply_added', 'ticket_resolved', 'ticket_reopened', 'ticket_closed'"
            ")",
            name="event_type_valid",
        ),
        sa.CheckConstraint(
            "visibility IN ('internal_only', 'customer_visible')",
            name="visibility_valid",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name="fk_ticket_activity_events_actor_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_ticket_activity_events_organization_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name="fk_ticket_activity_events_ticket_id_tickets",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_ticket_activity_events"),
    )
    op.create_index(
        "ix_ticket_activity_events_org_ticket_created",
        "ticket_activity_events",
        ["organization_id", "ticket_id", "created_at"],
        unique=False,
    )

    for table_name in ("ticket_messages", "ticket_activity_events"):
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

    op.execute(
        """
        CREATE POLICY user_self_grants_organization_support_grants
        ON organization_support_grants
        FOR SELECT
        USING (
            NULLIF(current_setting('app.current_user_id', true), '') IS NOT NULL
            AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
        );
        """
    )


def downgrade() -> None:
    """Drop M03 RLS policies, tables, and tickets.priority column."""
    op.execute(
        "DROP POLICY IF EXISTS user_self_grants_organization_support_grants "
        "ON organization_support_grants;"
    )

    for table_name in ("ticket_activity_events", "ticket_messages"):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table_name} ON {table_name};")
        op.execute(f"ALTER TABLE {table_name} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table_name} DISABLE ROW LEVEL SECURITY;")

    op.drop_index(
        "ix_ticket_activity_events_org_ticket_created",
        table_name="ticket_activity_events",
    )
    op.drop_table("ticket_activity_events")

    op.drop_index("ix_ticket_messages_org_ticket_created", table_name="ticket_messages")
    op.drop_table("ticket_messages")

    op.drop_index("ix_tickets_org_priority_created_at", table_name="tickets")
    op.drop_constraint(op.f("ck_tickets_priority_valid"), "tickets", type_="check")
    op.drop_column("tickets", "priority")
