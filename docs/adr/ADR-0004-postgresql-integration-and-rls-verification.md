# ADR-0004: PostgreSQL 16 Integration, Non-Owner RLS & Concurrency Verification

- **Status**: Accepted
- **Date**: 2026-12-07
- **Milestone**: M13 — PostgreSQL Integration, RLS & Concurrency Verification

## Context

SQLite unit tests and offline Alembic `--sql` compilation cannot verify PostgreSQL-specific `FORCE ROW LEVEL SECURITY` policies, `WITH CHECK` insert enforcement, `FOR UPDATE SKIP LOCKED` row-locking concurrency, or transaction-local `set_config(..., true)` pool cleanup.

## Decision

1. **Dedicated CI `postgres-integration` Job**: Run PostgreSQL 16 in GitHub Actions with `REQUIRE_POSTGRES_INTEGRATION=1` so integration tests never silently skip in CI.
2. **Two-Role Test Topology**: Separate `nexttrace_owner` (migrations & cleanup) from `nexttrace_app` (`NOSUPERUSER`, `NOBYPASSRLS`, non-owner) so RLS policies are exercised identically to production.
3. **Catalog + Behavioral RLS Matrix**: Verify `pg_class`, `pg_policies`, and `pg_roles` alongside real cross-tenant `SELECT`/`INSERT`/`UPDATE`/`DELETE` isolation, pool PID reuse, `SKIP LOCKED` outbox workers, concurrent SLA escalation evaluation, M11 storage compensation, and FastAPI end-to-end flows.

## Consequences

- Developer machines without local PostgreSQL can continue running `pytest -m "not integration"` cleanly.
- Every push and PR to `main` validates real PostgreSQL 16 migrations, RLS, and worker concurrency.
