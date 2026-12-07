# Database & Row-Level Security (RLS) Audit

## Scope

- **ORM Tables Inspected**: 55 tables in `Base.metadata` across `apps/api/app/models/`.
- **Organization-Owned Tables**: 30 tables with an `organization_id` column (24 non-nullable `organization_id`, 6 nullable `organization_id` for global-or-org Knowledge/Runbook entities).
- **Alembic Migrations**: 14 revisions (`20261203_0001` through `20261207_0014`), single linear head (`20261207_0014`).

## RLS Coverage Verification

All 30 `organization_id`-scoped tables have `ENABLE ROW LEVEL SECURITY`, `FORCE ROW LEVEL SECURITY`, and tenant isolation policies (`app.current_organization_id`) defined in the Alembic migrations:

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

## Transaction-Local Context

`apps/api/app/tenancy/context.py` binds `app.current_organization_id` and `app.current_user_id` using `set_config(..., true)` (transaction-local `is_local=true`), preventing pooled connection context leakage.

## Offline Migration Verification & Live Limitations

- `alembic history`: clean linear chain `<base> -> 20261207_0014 (head)`.
- `alembic upgrade head --sql`: exited `0`.
- `alembic downgrade 20261207_0014:base --sql`: exited `0`.
- **Limitation**: Live PostgreSQL RLS enforcement tests in `apps/api/tests/test_database.py` (3 tests) were **skipped** because PostgreSQL / `TEST_DATABASE_URL` is not available in this local environment.
