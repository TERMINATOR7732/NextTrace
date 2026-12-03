"""M00 baseline revision (establishes Alembic revision tracking with no domain tables).

Revision ID: 20261203_0001
Revises:
Create Date: 2026-12-03 00:00:00
"""

from collections.abc import Sequence

revision: str = "20261203_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Establish baseline schema version without premature business tables."""
    pass


def downgrade() -> None:
    """Revert baseline schema version."""
    pass
