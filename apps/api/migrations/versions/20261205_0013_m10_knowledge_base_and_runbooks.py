"""M10 Knowledge Base & Runbook Management tables with tenant RLS."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261205_0013"
down_revision: str | None = "20261204_0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NULLABLE_RLS_TABLES = (
    "knowledge_articles",
    "knowledge_article_links",
    "knowledge_article_feedback",
    "runbooks",
    "runbook_links",
    "runbook_execution_sessions",
)


def _enable_nullable_tenant_rls(table_name: str) -> None:
    op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY {table_name}_tenant_isolation
        ON {table_name}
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


def _disable_tenant_rls(table_name: str) -> None:
    op.execute(f"DROP POLICY IF EXISTS {table_name}_tenant_isolation ON {table_name}")


def upgrade() -> None:
    op.create_table(
        "knowledge_articles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("reference", sa.String(length=32), nullable=False, unique=True),
        sa.Column("article_type", sa.String(length=40), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("product_service", sa.String(length=120), nullable=True),
        sa.Column("visibility", sa.String(length=32), nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("current_published_revision_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "superseded_by_article_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("knowledge_articles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_review_due_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "article_type IN ('troubleshooting_guide', 'technical_reference', 'known_error', "
            "'faq', 'configuration_guide', 'resolution_guide', 'internal_procedure')",
            name="ck_knowledge_articles_article_type_valid",
        ),
        sa.CheckConstraint(
            "visibility IN ('internal_only', 'customer_visible', 'organization_restricted')",
            name="ck_knowledge_articles_visibility_valid",
        ),
        sa.CheckConstraint(
            "(visibility != 'organization_restricted') OR (organization_id IS NOT NULL)",
            name="ck_knowledge_articles_org_restricted_requires_org",
        ),
    )
    op.create_index(
        "ix_kb_articles_vis_cat", "knowledge_articles", ["visibility", "category", "is_archived"]
    )
    op.create_index("ix_kb_articles_org", "knowledge_articles", ["organization_id"])

    op.create_table(
        "knowledge_article_revisions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "article_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("knowledge_articles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.String(length=500), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("tags_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("is_immutable", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "author_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "reviewer_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "published_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "source_ticket_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("tickets.id", ondelete="SET NULL"),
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
        sa.UniqueConstraint("article_id", "version_number", name="uq_kb_article_rev_num"),
        sa.CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'published', 'archived', 'superseded')",
            name="ck_knowledge_article_revisions_status_valid",
        ),
    )
    op.create_index(
        "ix_kb_revisions_article_status",
        "knowledge_article_revisions",
        ["article_id", "status"],
    )

    op.create_table(
        "knowledge_article_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "article_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("knowledge_articles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "revision_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("knowledge_article_revisions.id", ondelete="SET NULL"),
            nullable=True,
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
        "ix_kb_events_article_created",
        "knowledge_article_events",
        ["article_id", "created_at"],
    )

    op.create_table(
        "knowledge_article_links",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "article_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("knowledge_articles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("target_type", sa.String(length=24), nullable=False),
        sa.Column("target_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("relationship_kind", sa.String(length=48), nullable=False),
        sa.Column(
            "linked_by_user_id",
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
        sa.UniqueConstraint(
            "article_id", "target_type", "target_id", name="uq_kb_article_link_target"
        ),
        sa.CheckConstraint(
            "target_type IN ('article', 'ticket', 'incident', 'problem')",
            name="ck_knowledge_article_links_target_type_valid",
        ),
    )
    op.create_index("ix_kb_links_target", "knowledge_article_links", ["target_type", "target_id"])
    op.create_index("ix_kb_links_org", "knowledge_article_links", ["organization_id"])

    op.create_table(
        "knowledge_article_feedback",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "article_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("knowledge_articles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "revision_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("knowledge_article_revisions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("is_helpful", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("is_outdated_report", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_incorrect_report", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("report_details", sa.Text(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.UniqueConstraint("revision_id", "user_id", name="uq_kb_feedback_rev_user"),
    )
    op.create_index("ix_kb_feedback_article", "knowledge_article_feedback", ["article_id"])
    op.create_index("ix_kb_feedback_org", "knowledge_article_feedback", ["organization_id"])

    op.create_table(
        "runbooks",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("reference", sa.String(length=32), nullable=False, unique=True),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("product_service", sa.String(length=120), nullable=True),
        sa.Column("severity_applicability", sa.String(length=64), nullable=False),
        sa.Column("required_permission", sa.String(length=96), nullable=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("current_published_revision_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_review_due_at", sa.DateTime(timezone=True), nullable=True),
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
    op.create_index("ix_runbooks_cat_archived", "runbooks", ["category", "is_archived"])
    op.create_index("ix_runbooks_org", "runbooks", ["organization_id"])

    op.create_table(
        "runbook_revisions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "runbook_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("runbooks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("preconditions", sa.Text(), nullable=True),
        sa.Column("safety_warnings", sa.Text(), nullable=True),
        sa.Column("failure_rollback_guidance", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("is_immutable", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "author_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "reviewer_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "published_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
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
        sa.UniqueConstraint("runbook_id", "version_number", name="uq_runbook_rev_num"),
        sa.CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'published', 'archived', 'superseded')",
            name="ck_runbook_revisions_status_valid",
        ),
    )
    op.create_index("ix_runbook_revisions_rb_status", "runbook_revisions", ["runbook_id", "status"])

    op.create_table(
        "runbook_steps",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "revision_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("runbook_revisions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column("step_type", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("expected_result", sa.Text(), nullable=True),
        sa.Column("validation_instructions", sa.Text(), nullable=True),
        sa.Column("is_mandatory", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("diagnostic_capability_id", sa.String(length=96), nullable=True),
        sa.UniqueConstraint("revision_id", "step_order", name="uq_runbook_step_order"),
        sa.CheckConstraint(
            "step_type IN ('instruction', 'check', 'decision', 'validation', 'warning', "
            "'approval_required', 'manual_action')",
            name="ck_runbook_steps_step_type_valid",
        ),
    )

    op.create_table(
        "runbook_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "runbook_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("runbooks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "revision_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("runbook_revisions.id", ondelete="SET NULL"),
            nullable=True,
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
    op.create_index("ix_runbook_events_rb_created", "runbook_events", ["runbook_id", "created_at"])

    op.create_table(
        "runbook_links",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "runbook_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("runbooks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("target_type", sa.String(length=24), nullable=False),
        sa.Column("target_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "linked_by_user_id",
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
        sa.UniqueConstraint(
            "runbook_id", "target_type", "target_id", name="uq_runbook_link_target"
        ),
        sa.CheckConstraint(
            "target_type IN ('article', 'ticket', 'incident', 'problem')",
            name="ck_runbook_links_target_type_valid",
        ),
    )
    op.create_index("ix_runbook_links_target", "runbook_links", ["target_type", "target_id"])
    op.create_index("ix_runbook_links_org", "runbook_links", ["organization_id"])

    op.create_table(
        "runbook_execution_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "runbook_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("runbooks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "runbook_revision_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("runbook_revisions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "ticket_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("tickets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "incident_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("incidents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "executed_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("current_step_order", sa.Integer(), nullable=False),
        sa.Column("outcome_summary", sa.Text(), nullable=True),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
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
            "status IN ('in_progress', 'completed', 'failed', 'cancelled', 'abandoned')",
            name="ck_runbook_execution_sessions_status_valid",
        ),
    )
    op.create_index(
        "ix_rb_sessions_runbook", "runbook_execution_sessions", ["runbook_id", "started_at"]
    )
    op.create_index("ix_rb_sessions_ticket", "runbook_execution_sessions", ["ticket_id"])
    op.create_index("ix_rb_sessions_org", "runbook_execution_sessions", ["organization_id"])

    op.create_table(
        "runbook_step_executions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "session_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("runbook_execution_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "runbook_step_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("runbook_steps.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("skip_reason", sa.Text(), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("user_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("validation_result", sa.Text(), nullable=True),
        sa.Column("validation_source", sa.String(length=24), nullable=False),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "completed_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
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
        sa.UniqueConstraint("session_id", "runbook_step_id", name="uq_rb_step_exec"),
        sa.CheckConstraint(
            "status IN ('pending', 'completed', 'skipped', 'failed', 'validated')",
            name="ck_runbook_step_executions_status_valid",
        ),
        sa.CheckConstraint(
            "validation_source IN ('none', 'user_confirmed', 'system_verified')",
            name="ck_runbook_step_executions_validation_source_valid",
        ),
    )

    for table in _NULLABLE_RLS_TABLES:
        _enable_nullable_tenant_rls(table)


def downgrade() -> None:
    for table in reversed(_NULLABLE_RLS_TABLES):
        _disable_tenant_rls(table)

    op.drop_table("runbook_step_executions")

    op.drop_index("ix_rb_sessions_org", table_name="runbook_execution_sessions")
    op.drop_index("ix_rb_sessions_ticket", table_name="runbook_execution_sessions")
    op.drop_index("ix_rb_sessions_runbook", table_name="runbook_execution_sessions")
    op.drop_table("runbook_execution_sessions")

    op.drop_index("ix_runbook_links_org", table_name="runbook_links")
    op.drop_index("ix_runbook_links_target", table_name="runbook_links")
    op.drop_table("runbook_links")

    op.drop_index("ix_runbook_events_rb_created", table_name="runbook_events")
    op.drop_table("runbook_events")

    op.drop_table("runbook_steps")

    op.drop_index("ix_runbook_revisions_rb_status", table_name="runbook_revisions")
    op.drop_table("runbook_revisions")

    op.drop_index("ix_runbooks_org", table_name="runbooks")
    op.drop_index("ix_runbooks_cat_archived", table_name="runbooks")
    op.drop_table("runbooks")

    op.drop_index("ix_kb_feedback_org", table_name="knowledge_article_feedback")
    op.drop_index("ix_kb_feedback_article", table_name="knowledge_article_feedback")
    op.drop_table("knowledge_article_feedback")

    op.drop_index("ix_kb_links_org", table_name="knowledge_article_links")
    op.drop_index("ix_kb_links_target", table_name="knowledge_article_links")
    op.drop_table("knowledge_article_links")

    op.drop_index("ix_kb_events_article_created", table_name="knowledge_article_events")
    op.drop_table("knowledge_article_events")

    op.drop_index("ix_kb_revisions_article_status", table_name="knowledge_article_revisions")
    op.drop_table("knowledge_article_revisions")

    op.drop_index("ix_kb_articles_org", table_name="knowledge_articles")
    op.drop_index("ix_kb_articles_vis_cat", table_name="knowledge_articles")
    op.drop_table("knowledge_articles")
