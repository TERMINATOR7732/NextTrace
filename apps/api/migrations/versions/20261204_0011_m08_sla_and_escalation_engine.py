"""M08 SLA policies, business calendars, ticket SLA instances, events, and escalations."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261204_0011"
down_revision: str | None = "20261204_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RLS_TABLES = (
    "business_calendars",
    "escalation_policies",
    "escalation_levels",
    "sla_policies",
    "ticket_sla_instances",
    "ticket_sla_events",
    "ticket_escalations",
)


def _enable_tenant_rls(table_name: str) -> None:
    op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY {table_name}_tenant_isolation
        ON {table_name}
        USING (
            organization_id = NULLIF(current_setting('app.current_organization_id', true), '')::uuid
        )
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.current_organization_id', true), '')::uuid
        )
        """
    )


def _disable_tenant_rls(table_name: str) -> None:
    op.execute(f"DROP POLICY IF EXISTS {table_name}_tenant_isolation ON {table_name}")


def upgrade() -> None:
    op.create_table(
        "business_calendars",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("working_days_json", sa.JSON(), nullable=False),
        sa.Column("working_intervals_json", sa.JSON(), nullable=False),
        sa.Column("holidays_json", sa.JSON(), nullable=False),
        sa.Column("exceptional_working_days_json", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_business_calendars_org_active",
        "business_calendars",
        ["organization_id", "is_active"],
    )

    op.create_table(
        "escalation_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_escalation_policies_org_active",
        "escalation_policies",
        ["organization_id", "is_active"],
    )

    op.create_table(
        "escalation_levels",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "escalation_policy_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("escalation_policies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("level_order", sa.Integer(), nullable=False),
        sa.Column("sla_metric", sa.String(length=32), nullable=False),
        sa.Column("trigger_offset_minutes", sa.Integer(), nullable=False),
        sa.Column("target_type", sa.String(length=32), nullable=False),
        sa.Column("target_role_key", sa.String(length=64), nullable=True),
        sa.Column(
            "require_acknowledgement",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.UniqueConstraint(
            "escalation_policy_id", "level_order", name="uq_esc_policy_level_order"
        ),
        sa.CheckConstraint(
            "sla_metric IN ('first_response', 'resolution')",
            name="ck_escalation_levels_sla_metric_valid",
        ),
        sa.CheckConstraint(
            "target_type IN ('assigned_pse', 'support_manager', 'org_support_lead')",
            name="ck_escalation_levels_target_type_valid",
        ),
    )
    op.create_index(
        "ix_escalation_levels_org_policy",
        "escalation_levels",
        ["organization_id", "escalation_policy_id"],
    )

    op.create_table(
        "sla_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "effective_from",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("effective_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("priorities_json", sa.JSON(), nullable=False),
        sa.Column("categories_json", sa.JSON(), nullable=True),
        sa.Column("first_response_target_minutes", sa.Integer(), nullable=False),
        sa.Column("resolution_target_minutes", sa.Integer(), nullable=False),
        sa.Column(
            "use_business_hours",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "business_calendar_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("business_calendars.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "pause_on_waiting_on_customer",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "escalation_policy_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("escalation_policies.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "first_response_target_minutes > 0",
            name="ck_sla_policies_first_resp_positive",
        ),
        sa.CheckConstraint(
            "resolution_target_minutes > 0",
            name="ck_sla_policies_resolution_positive",
        ),
        sa.CheckConstraint("version >= 1", name="ck_sla_policies_version_positive"),
    )
    op.create_index(
        "ix_sla_policies_org_active",
        "sla_policies",
        ["organization_id", "is_active"],
    )

    op.create_table(
        "ticket_sla_instances",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "ticket_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sla_policy_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("sla_policies.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("policy_name", sa.String(length=120), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("policy_snapshot_json", sa.JSON(), nullable=False),
        sa.Column("first_response_deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolution_deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("first_response_met_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_met_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_response_breached_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_breached_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "first_response_status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'active'"),
        ),
        sa.Column(
            "resolution_status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'active'"),
        ),
        sa.Column("is_paused", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "accumulated_paused_seconds",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "last_calculated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.UniqueConstraint("ticket_id", name="uq_ticket_sla_ticket_id"),
        sa.CheckConstraint(
            "accumulated_paused_seconds >= 0",
            name="ck_ticket_sla_instances_paused_non_negative",
        ),
        sa.CheckConstraint(
            "first_response_status IN ('active', 'paused', 'met', 'breached')",
            name="ck_ticket_sla_instances_first_resp_status_valid",
        ),
        sa.CheckConstraint(
            "resolution_status IN ('active', 'paused', 'met', 'breached')",
            name="ck_ticket_sla_instances_resolution_status_valid",
        ),
    )
    op.create_index(
        "ix_ticket_sla_org_resp_deadline",
        "ticket_sla_instances",
        ["organization_id", "first_response_deadline_at"],
    )
    op.create_index(
        "ix_ticket_sla_org_res_deadline",
        "ticket_sla_instances",
        ["organization_id", "resolution_deadline_at"],
    )
    op.create_index(
        "ix_ticket_sla_active_scan",
        "ticket_sla_instances",
        ["first_response_status", "resolution_status"],
    )

    op.create_table(
        "ticket_sla_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "ticket_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "ticket_sla_instance_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("ticket_sla_instances.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "actor_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("summary", sa.String(length=255), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_ticket_sla_events_org_ticket",
        "ticket_sla_events",
        ["organization_id", "ticket_id", "created_at"],
    )
    op.create_index(
        "ix_ticket_sla_events_instance",
        "ticket_sla_events",
        ["ticket_sla_instance_id", "created_at"],
    )

    op.create_table(
        "ticket_escalations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "ticket_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "ticket_sla_instance_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("ticket_sla_instances.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "escalation_level_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("escalation_levels.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("level_order", sa.Integer(), nullable=False),
        sa.Column("sla_metric", sa.String(length=32), nullable=False),
        sa.Column("target_type", sa.String(length=32), nullable=False),
        sa.Column(
            "target_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'open'"),
        ),
        sa.Column(
            "triggered_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "acknowledged_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "resolved_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.UniqueConstraint(
            "ticket_sla_instance_id",
            "escalation_level_id",
            name="uq_ticket_esc_instance_level",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'acknowledged', 'resolved')",
            name="ck_ticket_escalations_status_valid",
        ),
    )
    op.create_index(
        "ix_ticket_escalations_org_status",
        "ticket_escalations",
        ["organization_id", "status"],
    )
    op.create_index(
        "ix_ticket_escalations_ticket",
        "ticket_escalations",
        ["ticket_id", "triggered_at"],
    )

    for table in _RLS_TABLES:
        _enable_tenant_rls(table)


def downgrade() -> None:
    for table in reversed(_RLS_TABLES):
        _disable_tenant_rls(table)

    op.drop_index("ix_ticket_escalations_ticket", table_name="ticket_escalations")
    op.drop_index("ix_ticket_escalations_org_status", table_name="ticket_escalations")
    op.drop_table("ticket_escalations")

    op.drop_index("ix_ticket_sla_events_instance", table_name="ticket_sla_events")
    op.drop_index("ix_ticket_sla_events_org_ticket", table_name="ticket_sla_events")
    op.drop_table("ticket_sla_events")

    op.drop_index("ix_ticket_sla_active_scan", table_name="ticket_sla_instances")
    op.drop_index("ix_ticket_sla_org_res_deadline", table_name="ticket_sla_instances")
    op.drop_index("ix_ticket_sla_org_resp_deadline", table_name="ticket_sla_instances")
    op.drop_table("ticket_sla_instances")

    op.drop_index("ix_sla_policies_org_active", table_name="sla_policies")
    op.drop_table("sla_policies")

    op.drop_index("ix_escalation_levels_org_policy", table_name="escalation_levels")
    op.drop_table("escalation_levels")

    op.drop_index("ix_escalation_policies_org_active", table_name="escalation_policies")
    op.drop_table("escalation_policies")

    op.drop_index("ix_business_calendars_org_active", table_name="business_calendars")
    op.drop_table("business_calendars")
