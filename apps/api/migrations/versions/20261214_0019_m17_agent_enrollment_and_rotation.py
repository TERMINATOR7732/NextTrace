"""M17 agent enrollment code revocation and device credential rotation tracking.

Revision ID: 20261214_0019
Revises: 20261213_0018
Create Date: 2026-12-14 11:35:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261214_0019"
down_revision: str | Sequence[str] | None = "20261213_0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add code revocation tracking and device credential rotation timestamp."""
    op.add_column(
        "agent_enrollment_codes",
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "agent_enrollment_codes",
        sa.Column("revoked_by_user_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_agent_enrollment_codes_revoked_by_user_id_users",
        "agent_enrollment_codes",
        "users",
        ["revoked_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "diagnostic_agent_devices",
        sa.Column("credential_rotated_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Revert M17 agent columns."""
    op.drop_column("diagnostic_agent_devices", "credential_rotated_at")
    op.drop_constraint(
        "fk_agent_enrollment_codes_revoked_by_user_id_users",
        "agent_enrollment_codes",
        type_="foreignkey",
    )
    op.drop_column("agent_enrollment_codes", "revoked_by_user_id")
    op.drop_column("agent_enrollment_codes", "revoked_at")
