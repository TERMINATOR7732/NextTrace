# Database & Row-Level Security (RLS) Audit

## Scope

- **ORM Tables Inspected**: 60 tables in `Base.metadata` across `apps/api/app/models/`.
- **Organization-Owned / RLS-Protected Tables**: 35 tables with `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` across migrations (30 `organization_id`-scoped tables from M01-M11 plus 5 M12 notification tables scoped by `organization_id`/`recipient_user_id` or `user_id`).
- **Alembic Migrations**: 15 revisions (`20261203_0001` through `20261207_0015`), single linear head (`20261207_0015`).

## RLS Coverage Verification

All tenant-owned and user-notification tables have `ENABLE ROW LEVEL SECURITY`, `FORCE ROW LEVEL SECURITY`, and isolation policies (`app.current_organization_id` / `app.current_user_id`) defined in the Alembic migrations:

- `20261203_0004`: `organization_memberships`, `organization_support_grants`
- `20261203_0005`: `tickets`, `customer_ticket_events`
- `20261203_0006`: `ticket_messages`, `ticket_activity_events` (plus `user_self_grants_organization_support_grants` using `app.current_user_id`)
- `20261204_0008`: `investigation_evidence`
- `20261204_0009`: `diagnostic_agent_jobs`
- `20261204_0010`: `organization_diagnostic_target_policies`
- `20261204_0011`: `business_calendars`, `escalation_policies`, `escalation_levels`, `sla_policies`, `ticket_sla_instances`, `ticket_sla_events`, `ticket_escalations`
- `20261204_0012`: `incident_organizations`, `incident_ticket_links`, `incident_evidence_links`, `incident_customer_updates`, `problem_ticket_links`, `problem_evidence_links`
- `20261205_0013`: `knowledge_articles`, `knowledge_article_links`, `knowledge_article_feedback`, `runbooks`, `runbook_links`, `runbook_execution_sessions` (nullable `organization_id IS NULL OR organization_id = current_setting('app.current_organization_id', true)::uuid`)
- `20261207_0014`: `file_attachments`, `attachment_audit_events`
- `20261207_0015`: `notifications`, `notification_outbox` (`app.current_organization_id` / `app.current_user_id`), `notification_delivery_attempts` (`app.current_organization_id`), `notification_preferences`, `notification_preference_audit_events` (`app.current_user_id`)

## Transaction-Local Context

`apps/api/app/tenancy/context.py` binds `app.current_organization_id` and `app.current_user_id` using `set_config(..., true)` (transaction-local `is_local=true`), preventing pooled connection context leakage.

## Offline Migration Verification & CI PostgreSQL Suite

- `alembic history`: clean linear chain `<base> -> 20261207_0015 (head)`.
- `alembic upgrade head --sql`: exited `0`.
- `alembic downgrade 20261207_0015:base --sql`: exited `0`.
- **PostgreSQL 16 CI Verification (`postgres-integration`)**: Automated catalog (`pg_class`, `pg_policies`, `pg_roles`) and behavioral RLS isolation tests run in GitHub Actions against PostgreSQL 16 using non-superuser `nexttrace_app`. See [RLS_VERIFICATION_RESULTS.md](RLS_VERIFICATION_RESULTS.md) and [POSTGRESQL_INTEGRATION_TESTING.md](POSTGRESQL_INTEGRATION_TESTING.md).
- **Local Limitation**: When `TEST_DATABASE_URL` is unset on a developer workstation without local PostgreSQL, `@pytest.mark.integration` tests skip cleanly.
