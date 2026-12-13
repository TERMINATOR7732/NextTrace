"""M16.1: allow same-tenant or internal-actor enqueue inserts into notification_outbox."""

from collections.abc import Sequence

from alembic import op

revision: str = "20261213_0018"
down_revision: str | None = "20261211_0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS tenant_and_recipient_isolation_notification_outbox "
        "ON notification_outbox;"
    )
    op.execute(
        """
        CREATE POLICY tenant_and_recipient_read_update_notification_outbox
            ON notification_outbox
            FOR SELECT
            USING (
                (
                    NULLIF(current_setting('app.current_organization_id', true), '') IS NOT NULL
                    OR NULLIF(current_setting('app.current_user_id', true), '') IS NOT NULL
                )
                AND (
                    organization_id IS NULL
                    OR NULLIF(current_setting('app.current_organization_id', true), '') IS NULL
                    OR organization_id = NULLIF(
                        current_setting('app.current_organization_id', true), ''
                    )::uuid
                )
                AND (
                    NULLIF(current_setting('app.current_user_id', true), '') IS NULL
                    OR recipient_user_id = NULLIF(
                        current_setting('app.current_user_id', true), ''
                    )::uuid
                )
            );
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_or_actor_enqueue_notification_outbox
            ON notification_outbox
            FOR INSERT
            WITH CHECK (
                (
                    organization_id IS NOT NULL
                    AND NULLIF(current_setting('app.current_organization_id', true), '') IS NOT NULL
                    AND organization_id = NULLIF(
                        current_setting('app.current_organization_id', true), ''
                    )::uuid
                )
                OR (
                    organization_id IS NULL
                    AND NULLIF(current_setting('app.current_user_id', true), '') IS NOT NULL
                )
            );
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_and_recipient_modify_notification_outbox
            ON notification_outbox
            FOR UPDATE
            USING (
                (
                    NULLIF(current_setting('app.current_organization_id', true), '') IS NOT NULL
                    OR NULLIF(current_setting('app.current_user_id', true), '') IS NOT NULL
                )
                AND (
                    organization_id IS NULL
                    OR NULLIF(current_setting('app.current_organization_id', true), '') IS NULL
                    OR organization_id = NULLIF(
                        current_setting('app.current_organization_id', true), ''
                    )::uuid
                )
                AND (
                    NULLIF(current_setting('app.current_user_id', true), '') IS NULL
                    OR recipient_user_id = NULLIF(
                        current_setting('app.current_user_id', true), ''
                    )::uuid
                )
            )
            WITH CHECK (
                (
                    NULLIF(current_setting('app.current_organization_id', true), '') IS NOT NULL
                    OR NULLIF(current_setting('app.current_user_id', true), '') IS NOT NULL
                )
                AND (
                    organization_id IS NULL
                    OR NULLIF(current_setting('app.current_organization_id', true), '') IS NULL
                    OR organization_id = NULLIF(
                        current_setting('app.current_organization_id', true), ''
                    )::uuid
                )
            );
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_and_recipient_delete_notification_outbox
            ON notification_outbox
            FOR DELETE
            USING (
                (
                    NULLIF(current_setting('app.current_organization_id', true), '') IS NOT NULL
                    OR NULLIF(current_setting('app.current_user_id', true), '') IS NOT NULL
                )
                AND (
                    organization_id IS NULL
                    OR NULLIF(current_setting('app.current_organization_id', true), '') IS NULL
                    OR organization_id = NULLIF(
                        current_setting('app.current_organization_id', true), ''
                    )::uuid
                )
                AND (
                    NULLIF(current_setting('app.current_user_id', true), '') IS NULL
                    OR recipient_user_id = NULLIF(
                        current_setting('app.current_user_id', true), ''
                    )::uuid
                )
            );
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS tenant_and_recipient_read_update_notification_outbox "
        "ON notification_outbox;"
    )
    op.execute(
        "DROP POLICY IF EXISTS tenant_or_actor_enqueue_notification_outbox "
        "ON notification_outbox;"
    )
    op.execute(
        "DROP POLICY IF EXISTS tenant_and_recipient_modify_notification_outbox "
        "ON notification_outbox;"
    )
    op.execute(
        "DROP POLICY IF EXISTS tenant_and_recipient_delete_notification_outbox "
        "ON notification_outbox;"
    )
    op.execute(
        """
        CREATE POLICY tenant_and_recipient_isolation_notification_outbox
            ON notification_outbox
            USING (
                (
                    NULLIF(current_setting('app.current_organization_id', true), '') IS NOT NULL
                    OR NULLIF(current_setting('app.current_user_id', true), '') IS NOT NULL
                )
                AND (
                    organization_id IS NULL
                    OR NULLIF(current_setting('app.current_organization_id', true), '') IS NULL
                    OR organization_id = NULLIF(
                        current_setting('app.current_organization_id', true), ''
                    )::uuid
                )
                AND (
                    NULLIF(current_setting('app.current_user_id', true), '') IS NULL
                    OR recipient_user_id = NULLIF(
                        current_setting('app.current_user_id', true), ''
                    )::uuid
                )
            )
            WITH CHECK (
                (
                    NULLIF(current_setting('app.current_organization_id', true), '') IS NOT NULL
                    OR NULLIF(current_setting('app.current_user_id', true), '') IS NOT NULL
                )
                AND (
                    organization_id IS NULL
                    OR NULLIF(current_setting('app.current_organization_id', true), '') IS NULL
                    OR organization_id = NULLIF(
                        current_setting('app.current_organization_id', true), ''
                    )::uuid
                )
                AND (
                    NULLIF(current_setting('app.current_user_id', true), '') IS NULL
                    OR recipient_user_id = NULLIF(
                        current_setting('app.current_user_id', true), ''
                    )::uuid
                )
            );
        """
    )
