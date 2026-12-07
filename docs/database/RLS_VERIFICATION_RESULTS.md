# PostgreSQL RLS Verification Results (M13)

## Catalog & Coverage Scope

- **ORM Tables Inspected**: 60 tables in `Base.metadata`.
- **RLS-Protected Tables Verified in PostgreSQL 16**: **35 tables** (33 `organization_id`-scoped tables + 2 user-owned notification preference/audit tables).
- **Non-Tenant Global Tables (Documented Exemptions)**: 25 global tables (`users`, `organizations`, `roles`, `permissions`, `role_permissions`, `user_global_roles`, `user_credentials`, `user_sessions`, `auth_login_attempts`, `auth_audit_events`, `agent_enrollment_codes`, `diagnostic_agent_devices`, `incidents`, `incident_timeline_events`, `problems`, `problem_incident_links`, `problem_timeline_events`, `post_incident_reviews`, `post_incident_action_items`, `knowledge_article_revisions`, `knowledge_article_events`, `runbook_revisions`, `runbook_steps`, `runbook_events`, `runbook_step_executions`).

## Verified PostgreSQL Controls

`apps/api/tests/test_postgres_rls_and_migrations.py` verifies against PostgreSQL 16 (`nexttrace_app`, verified `rolsuper = false` and `rolbypassrls = false`):
- `pg_class.relrowsecurity = true` and `pg_class.relforcerowsecurity = true` on all 35 RLS tables.
- `pg_policies` contains policies with `WITH CHECK` clauses on all 35 RLS tables.
- Missing context (`app.current_organization_id` / `app.current_user_id` unset) and non-matching UUID context return `0` rows across all 35 RLS tables.
- Cross-tenant `SELECT`, `UPDATE`, `DELETE` return `0` rows/affected rows; cross-tenant `INSERT` raises PostgreSQL `InsufficientPrivilege` (`ProgrammingError`).
- User-owned `notification_preferences` enforce `app.current_user_id` isolation for reads and updates.
- Revoked support grants and `no_self_grant` DB check constraint are enforced.
