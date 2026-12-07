"""M07 sandboxed diagnostic execution fields, target policies, and status constraints."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261204_0010"
down_revision: str | None = "20261204_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "diagnostic_agent_jobs",
        sa.Column(
            "capability_version",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'1.0.0'"),
        ),
    )
    op.add_column(
        "diagnostic_agent_jobs",
        sa.Column(
            "parameters_json",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
    )
    op.add_column(
        "diagnostic_agent_jobs",
        sa.Column("target_policy_json", sa.JSON(), nullable=True),
    )
    op.add_column(
        "diagnostic_agent_jobs",
        sa.Column("result_json", sa.JSON(), nullable=True),
    )
    op.add_column(
        "diagnostic_agent_jobs",
        sa.Column("error_code", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "diagnostic_agent_jobs",
        sa.Column("error_message", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "diagnostic_agent_jobs",
        sa.Column(
            "evidence_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("investigation_evidence.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "diagnostic_agent_jobs",
        sa.Column("sandbox_provider", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "diagnostic_agent_jobs",
        sa.Column("image_digest", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "diagnostic_agent_jobs",
        sa.Column("duration_ms", sa.Integer(), nullable=True),
    )
    op.add_column(
        "diagnostic_agent_jobs",
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "diagnostic_agent_jobs",
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "diagnostic_agent_jobs",
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "diagnostic_agent_jobs",
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.drop_constraint(
        op.f("ck_diagnostic_agent_jobs_status_valid"),
        "diagnostic_agent_jobs",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_diagnostic_agent_jobs_status_valid"),
        "diagnostic_agent_jobs",
        "status IN ("
        "'pending', 'queued', 'claimed', 'validating', 'running', 'delivered', "
        "'succeeded', 'failed', 'expired', 'rejected', 'timed_out', 'cancelled', "
        "'sandbox_unavailable'"
        ")",
    )

    op.drop_constraint(
        op.f("ck_ticket_activity_events_event_type_valid"),
        "ticket_activity_events",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_ticket_activity_events_event_type_valid"),
        "ticket_activity_events",
        "event_type IN ("
        "'ticket_created', 'ticket_assigned', 'ticket_reassigned', "
        "'status_changed', 'priority_changed', 'internal_note_added', "
        "'customer_reply_added', 'ticket_resolved', 'ticket_reopened', "
        "'ticket_closed', 'evidence_added', 'evidence_updated', "
        "'diagnostic_job_created', 'diagnostic_job_completed', "
        "'diagnostic_job_failed', 'diagnostic_job_cancelled'"
        ")",
    )

    op.create_table(
        "organization_diagnostic_target_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("allowed_hostname", sa.String(length=255), nullable=False),
        sa.Column("allowed_ports_json", sa.JSON(), nullable=False),
        sa.Column(
            "allow_private_network",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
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
    )
    op.create_index(
        "ix_org_diag_target_org_host",
        "organization_diagnostic_target_policies",
        ["organization_id", "allowed_hostname"],
        unique=True,
    )

    op.execute(
        "ALTER TABLE organization_diagnostic_target_policies ENABLE ROW LEVEL SECURITY"
    )
    op.execute(
        "ALTER TABLE organization_diagnostic_target_policies FORCE ROW LEVEL SECURITY"
    )
    op.execute(
        """
        CREATE POLICY org_diag_target_policies_tenant_isolation
        ON organization_diagnostic_target_policies
        USING (
            organization_id = NULLIF(current_setting('app.current_organization_id', true), '')::uuid
        )
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.current_organization_id', true), '')::uuid
        )
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS org_diag_target_policies_tenant_isolation "
        "ON organization_diagnostic_target_policies"
    )
    op.drop_index(
        "ix_org_diag_target_org_host",
        table_name="organization_diagnostic_target_policies",
    )
    op.drop_table("organization_diagnostic_target_policies")

    op.drop_constraint(
        op.f("ck_ticket_activity_events_event_type_valid"),
        "ticket_activity_events",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_ticket_activity_events_event_type_valid"),
        "ticket_activity_events",
        "event_type IN ("
        "'ticket_created', 'ticket_assigned', 'ticket_reassigned', "
        "'status_changed', 'priority_changed', 'internal_note_added', "
        "'customer_reply_added', 'ticket_resolved', 'ticket_reopened', "
        "'ticket_closed', 'evidence_added', 'evidence_updated'"
        ")",
    )

    op.drop_constraint(
        op.f("ck_diagnostic_agent_jobs_status_valid"),
        "diagnostic_agent_jobs",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_diagnostic_agent_jobs_status_valid"),
        "diagnostic_agent_jobs",
        "status IN ('pending', 'delivered', 'expired', 'rejected')",
    )

    for col in (
        "cancelled_at",
        "completed_at",
        "started_at",
        "claimed_at",
        "duration_ms",
        "image_digest",
        "sandbox_provider",
        "evidence_id",
        "error_message",
        "error_code",
        "result_json",
        "target_policy_json",
        "parameters_json",
        "capability_version",
    ):
        op.drop_column("diagnostic_agent_jobs", col)
