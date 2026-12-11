"""M16: allow authenticated users to read their own organization memberships under RLS."""

from collections.abc import Sequence

from alembic import op

revision: str = "20261211_0017"
down_revision: str | None = "20261208_0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE POLICY membership_self_read
            ON organization_memberships
            FOR SELECT
            USING (
                NULLIF(current_setting('app.current_user_id', true), '') IS NOT NULL
                AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            );
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS membership_self_read ON organization_memberships;")
