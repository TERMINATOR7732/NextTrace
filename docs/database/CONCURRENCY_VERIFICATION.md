# PostgreSQL Concurrency & Connection-Pool Verification (M13)

## Connection Pool & Transaction Context Safety

`test_pg_connection_pool_isolation_and_context_cleanup` (`apps/api/tests/test_postgres_concurrency_and_storage.py`) uses `pool_size=1, max_overflow=0` so sequential sessions reuse the same `pg_backend_pid()`:
- `app.current_organization_id` (`set_config(..., true)`) is cleared on `COMMIT` and `ROLLBACK`.
- `get_db_session()` (`apps/api/app/database/session.py`) clears `bind_tenant_context(None)` in `finally` on both normal completion and exception paths.

## Notification Outbox (`FOR UPDATE SKIP LOCKED`)

`test_pg_outbox_for_update_skip_locked_and_lease_recovery` uses two concurrent PostgreSQL connections synchronized with `threading.Event`:
- Worker 1 claims row 1 and holds its row lock; Worker 2 skips locked row 1 and claims row 2 without blocking or duplicating delivery.
- Expired leases (`delivery_state = 'processing'` with `lease_expires_at <= now`) are reclaimed and delivered idempotently.

## SLA Scheduler Concurrency

`test_pg_sla_scheduler_concurrent_escalation_idempotency` synchronizes two concurrent `evaluate_sla_and_escalations_batch` threads via `threading.Barrier(2)` against PostgreSQL 16 and verifies idempotent single-escalation creation (`len(TicketEscalation) == 1`).
