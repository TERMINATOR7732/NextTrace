"""M14 worker heartbeats and PostgreSQL-backed API rate limiting buckets."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261208_0016"
down_revision: str | None = "20261207_0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "worker_heartbeats",
        sa.Column("worker_name", sa.String(length=64), nullable=False),
        sa.Column("worker_instance_id", sa.String(length=128), nullable=False),
        sa.Column("worker_version", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("host_name", sa.String(length=128), nullable=False),
        sa.Column("process_id", sa.Integer(), nullable=False),
        sa.Column("poll_interval_seconds", sa.Integer(), nullable=False),
        sa.Column("batch_size", sa.Integer(), nullable=False),
        sa.Column("last_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_failure_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column("last_stats_json", sa.JSON(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('starting', 'running', 'stopping', 'stopped', 'degraded')",
            name=op.f("ck_worker_heartbeats_status_valid"),
        ),
        sa.CheckConstraint(
            "poll_interval_seconds >= 1",
            name=op.f("ck_worker_heartbeats_poll_interval_positive"),
        ),
        sa.CheckConstraint(
            "batch_size >= 1",
            name=op.f("ck_worker_heartbeats_batch_size_positive"),
        ),
        sa.CheckConstraint(
            "consecutive_failures >= 0",
            name=op.f("ck_worker_heartbeats_failures_non_negative"),
        ),
        sa.PrimaryKeyConstraint("worker_name", name=op.f("pk_worker_heartbeats")),
    )

    op.create_table(
        "api_rate_limit_buckets",
        sa.Column("bucket_key", sa.String(length=128), nullable=False),
        sa.Column("scope", sa.String(length=24), nullable=False),
        sa.Column("route_group", sa.String(length=64), nullable=False),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_seconds", sa.Integer(), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.Column("blocked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "scope IN ('ip', 'user', 'organization')",
            name=op.f("ck_api_rate_limit_buckets_scope_valid"),
        ),
        sa.CheckConstraint(
            "window_seconds >= 1",
            name=op.f("ck_api_rate_limit_buckets_window_seconds_positive"),
        ),
        sa.CheckConstraint(
            "request_count >= 0",
            name=op.f("ck_api_rate_limit_buckets_request_count_non_negative"),
        ),
        sa.PrimaryKeyConstraint("bucket_key", name=op.f("pk_api_rate_limit_buckets")),
    )
    op.create_index(
        "ix_api_rate_limit_buckets_window_started",
        "api_rate_limit_buckets",
        ["window_started_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_api_rate_limit_buckets_window_started", table_name="api_rate_limit_buckets")
    op.drop_table("api_rate_limit_buckets")
    op.drop_table("worker_heartbeats")
