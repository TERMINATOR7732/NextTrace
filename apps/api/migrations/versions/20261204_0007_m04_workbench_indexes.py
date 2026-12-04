"""M04 PSE workbench query indexes on tickets.

Revision ID: 20261204_0007
Revises: 20261203_0006
Create Date: 2026-12-04 13:43:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261204_0007"
down_revision: str | Sequence[str] | None = "20261203_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add composite indexes supporting M04 workbench queue views and filters."""
    op.create_index(
        "ix_tickets_org_updated_at",
        "tickets",
        ["organization_id", "updated_at"],
        unique=False,
    )
    op.create_index(
        "ix_tickets_org_assignee_updated_at",
        "tickets",
        ["organization_id", "assigned_engineer_user_id", "updated_at"],
        unique=False,
    )
    op.create_index(
        "ix_tickets_org_product_updated_at",
        "tickets",
        ["organization_id", "product_service", "updated_at"],
        unique=False,
    )


def downgrade() -> None:
    """Drop M04 composite workbench indexes."""
    op.drop_index("ix_tickets_org_product_updated_at", table_name="tickets")
    op.drop_index("ix_tickets_org_assignee_updated_at", table_name="tickets")
    op.drop_index("ix_tickets_org_updated_at", table_name="tickets")
