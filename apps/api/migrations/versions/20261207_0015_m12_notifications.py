"""M12 notifications, preferences, transactional outbox, delivery attempts, and RLS.

Revision ID: 20261207_0015
Revises: 20261207_0014
Create Date: 2026-12-07 17:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0015"
down_revision: str | Sequence[str] | None = "20261207_0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ORG_AND_RECIPIENT_RLS_TABLES = ("notifications", "notification_outbox")
_ORG_OR_GLOBAL_RLS_TABLES = ("notification_delivery_attempts",)
_USER_OWNED_RLS_TABLES = (
    "notification_preferences",
    "notification_preference_audit_events",
)


def upgrade() -> None:
    """Create M12 notification tables with FORCE ROW LEVEL SECURITY."""
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("recipient_user_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=True),
        sa.Column("audience", sa.String(length=16), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("safe_summary", sa.String(length=500), nullable=False),
        sa.Column("resource_type", sa.String(length=32), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=True),
        sa.Column("is_mandatory", sa.Boolean(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "audience IN ('customer', 'internal')",
            name="ck_notifications_audience_valid",
        ),
        sa.CheckConstraint(
            "channel IN ('in_app', 'email')",
            name="ck_notifications_channel_valid",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_notifications_organization_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recipient_user_id"],
            ["users.id"],
            name="fk_notifications_recipient_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_notifications"),
        sa.UniqueConstraint(
            "recipient_user_id",
            "channel",
            "idempotency_key",
            name="uq_notifications_recipient_channel_idempotency",
        ),
    )
    op.create_index(
        "ix_notifications_recipient_created",
        "notifications",
        ["recipient_user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_notifications_recipient_read",
        "notifications",
        ["recipient_user_id", "read_at"],
        unique=False,
    )
    op.create_index(
        "ix_notifications_org_created",
        "notifications",
        ["organization_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=True),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("in_app_enabled", sa.Boolean(), nullable=False),
        sa.Column("email_enabled", sa.Boolean(), nullable=False),
        sa.Column("non_essential_enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_notification_preferences_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_notification_preferences_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_notification_preferences"),
        sa.UniqueConstraint(
            "user_id",
            "category",
            name="uq_notification_preferences_user_category",
        ),
    )
    op.create_index(
        "ix_notification_preferences_user",
        "notification_preferences",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "notification_outbox",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=True),
        sa.Column("recipient_user_id", sa.Uuid(), nullable=False),
        sa.Column("audience", sa.String(length=16), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("payload_version", sa.Integer(), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("delivery_state", sa.String(length=24), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_owner", sa.String(length=128), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column("correlation_id", sa.String(length=64), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "audience IN ('customer', 'internal')",
            name="ck_notification_outbox_audience_valid",
        ),
        sa.CheckConstraint(
            "channel IN ('in_app', 'email')",
            name="ck_notification_outbox_channel_valid",
        ),
        sa.CheckConstraint(
            "delivery_state IN ("
            "'pending', 'processing', 'delivered', 'failed', 'cancelled', 'permanently_failed'"
            ")",
            name="ck_notification_outbox_state_valid",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_notification_outbox_organization_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recipient_user_id"],
            ["users.id"],
            name="fk_notification_outbox_recipient_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_notification_outbox"),
        sa.UniqueConstraint(
            "recipient_user_id",
            "channel",
            "idempotency_key",
            name="uq_notification_outbox_recipient_channel_idempotency",
        ),
    )
    op.create_index(
        "ix_notification_outbox_state_next_attempt",
        "notification_outbox",
        ["delivery_state", "next_attempt_at"],
        unique=False,
    )
    op.create_index(
        "ix_notification_outbox_state_lease",
        "notification_outbox",
        ["delivery_state", "lease_expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_notification_outbox_org_created",
        "notification_outbox",
        ["organization_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "notification_delivery_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outbox_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=True),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("provider_name", sa.String(length=32), nullable=False),
        sa.Column("outcome", sa.String(length=24), nullable=False),
        sa.Column("safe_error_code", sa.String(length=64), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "outcome IN ('delivered', 'accepted', 'failed', 'cancelled')",
            name="ck_notification_delivery_attempts_outcome_valid",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_notification_delivery_attempts_organization_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["outbox_id"],
            ["notification_outbox.id"],
            name="fk_notification_delivery_attempts_outbox_id_notification_outbox",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_notification_delivery_attempts"),
    )
    op.create_index(
        "ix_notification_delivery_attempts_outbox",
        "notification_delivery_attempts",
        ["outbox_id", "attempt_number"],
        unique=False,
    )

    op.create_table(
        "notification_preference_audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=True),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("changes_json", sa.JSON(), nullable=False),
        sa.Column("correlation_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name="fk_notification_preference_audit_events_actor_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_notification_preference_audit_events_organization_id_organizations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_notification_preference_audit_events_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_notification_preference_audit_events"),
    )
    op.create_index(
        "ix_notification_pref_audit_user_created",
        "notification_preference_audit_events",
        ["user_id", "created_at"],
        unique=False,
    )

    # PostgreSQL RLS policies
    for table in _ORG_AND_RECIPIENT_RLS_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY tenant_and_recipient_isolation_{table} ON {table}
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
            )
            """
        )

    for table in _ORG_OR_GLOBAL_RLS_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation_{table} ON {table}
            USING (
                organization_id IS NULL
                OR organization_id = NULLIF(
                    current_setting('app.current_organization_id', true), ''
                )::uuid
            )
            WITH CHECK (
                organization_id IS NULL
                OR organization_id = NULLIF(
                    current_setting('app.current_organization_id', true), ''
                )::uuid
            )
            """
        )

    for table in _USER_OWNED_RLS_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY recipient_isolation_{table} ON {table}
            USING (
                user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            )
            WITH CHECK (
                user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            )
            """
        )


def downgrade() -> None:
    """Drop M12 RLS policies and tables cleanly."""
    for table in _USER_OWNED_RLS_TABLES:
        op.execute(f"DROP POLICY IF EXISTS recipient_isolation_{table} ON {table}")
    for table in _ORG_OR_GLOBAL_RLS_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")
    for table in _ORG_AND_RECIPIENT_RLS_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_and_recipient_isolation_{table} ON {table}")

    op.drop_index(
        "ix_notification_pref_audit_user_created",
        table_name="notification_preference_audit_events",
    )
    op.drop_table("notification_preference_audit_events")
    op.drop_index(
        "ix_notification_delivery_attempts_outbox",
        table_name="notification_delivery_attempts",
    )
    op.drop_table("notification_delivery_attempts")
    op.drop_index("ix_notification_outbox_org_created", table_name="notification_outbox")
    op.drop_index("ix_notification_outbox_state_lease", table_name="notification_outbox")
    op.drop_index("ix_notification_outbox_state_next_attempt", table_name="notification_outbox")
    op.drop_table("notification_outbox")
    op.drop_index("ix_notification_preferences_user", table_name="notification_preferences")
    op.drop_table("notification_preferences")
    op.drop_index("ix_notifications_org_created", table_name="notifications")
    op.drop_index("ix_notifications_recipient_read", table_name="notifications")
    op.drop_index("ix_notifications_recipient_created", table_name="notifications")
    op.drop_table("notifications")
