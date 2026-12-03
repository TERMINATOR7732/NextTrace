"""M02 customer tickets, customer ticket events, and PostgreSQL RLS policies.

Revision ID: 20261203_0005
Revises: 20261203_0004
Create Date: 2026-12-03 20:06:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261203_0005"
down_revision: str | Sequence[str] | None = "20261203_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create tickets and customer_ticket_events tables with FORCE RLS."""
    op.create_table(
        "tickets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("reference", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("product_service", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("impact", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("assigned_engineer_user_id", sa.Uuid(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('new', 'open', 'in_progress', 'waiting_on_customer', 'resolved', 'closed')",
            name="status_valid",
        ),
        sa.CheckConstraint(
            "impact IN ('low', 'medium', 'high', 'critical')",
            name="impact_valid",
        ),
        sa.CheckConstraint(
            "category IN ('bug', 'configuration', 'performance', 'security', "
            "'integration', 'question')",
            name="category_valid",
        ),
        sa.ForeignKeyConstraint(
            ["assigned_engineer_user_id"],
            ["users.id"],
            name="fk_tickets_assigned_engineer_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name="fk_tickets_created_by_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_tickets_organization_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_tickets"),
        sa.UniqueConstraint("reference", name="uq_tickets_reference"),
    )
    op.create_index(
        "ix_tickets_org_created_at",
        "tickets",
        ["organization_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_tickets_org_status_created_at",
        "tickets",
        ["organization_id", "status", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_tickets_assigned_engineer",
        "tickets",
        ["assigned_engineer_user_id"],
        unique=False,
    )

    op.create_table(
        "customer_ticket_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("summary", sa.String(length=256), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('ticket_created', 'status_changed')",
            name="event_type_valid",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name="fk_customer_ticket_events_actor_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_customer_ticket_events_organization_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name="fk_customer_ticket_events_ticket_id_tickets",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_customer_ticket_events"),
    )
    op.create_index(
        "ix_customer_ticket_events_org_ticket",
        "customer_ticket_events",
        ["organization_id", "ticket_id"],
        unique=False,
    )
    op.create_index(
        "ix_customer_ticket_events_created_at",
        "customer_ticket_events",
        ["created_at"],
        unique=False,
    )

    for table_name in ("tickets", "customer_ticket_events"):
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
    """Drop RLS policies and M02 ticket tables."""
    for table_name in ("customer_ticket_events", "tickets"):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table_name} ON {table_name};")
        op.execute(f"ALTER TABLE {table_name} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table_name} DISABLE ROW LEVEL SECURITY;")

    op.drop_index("ix_customer_ticket_events_created_at", table_name="customer_ticket_events")
    op.drop_index("ix_customer_ticket_events_org_ticket", table_name="customer_ticket_events")
    op.drop_table("customer_ticket_events")

    op.drop_index("ix_tickets_assigned_engineer", table_name="tickets")
    op.drop_index("ix_tickets_org_status_created_at", table_name="tickets")
    op.drop_index("ix_tickets_org_created_at", table_name="tickets")
    op.drop_table("tickets")
