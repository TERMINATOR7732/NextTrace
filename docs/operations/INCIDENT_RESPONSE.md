# Operational Incident Response Runbook

## Implementation Status

- **Implemented and tested:** Structured JSON logging with `X-Correlation-ID` propagation and secret redaction, `/api/v1/health` & `/api/v1/ready`, `/api/v1/internal/operations/health` (Platform Admin only), PostgreSQL-backed rate limiting (`429` + `Retry-After`), and worker `degraded` heartbeat reporting.
- **Implemented but not tested against a live external service:** External paging/alerting integrations.
- **Documented future operational recommendations:** On-call escalation rotations, log aggregation retention (Loki/OpenSearch/CloudWatch), and automated runbook triggers.

## Common Triage Procedures

### 1. API Readiness Failing (`GET /api/v1/ready` returns `503`)
1. Check PostgreSQL availability and connection pool saturation (`DB_POOL_SIZE` / `DB_MAX_OVERFLOW`).
2. Inspect structured JSON logs filtered by `correlation_id` or `logger="app.database.session"`.
3. Verify `alembic current` matches the deployed application revision.

### 2. Worker Heartbeat Stale or Degraded (`/api/v1/internal/operations/health`)
1. Inspect `workers[*].status`, `last_error_code`, and `consecutive_failures`.
2. If `last_error_code == "database_transient"`, verify PostgreSQL connectivity and role permissions.
3. Restart the affected worker (`app.workers.notification_worker` or `app.workers.sla_scheduler`); `FOR UPDATE SKIP LOCKED` and expired lease recovery safely resume unfinished work.

### 3. Elevated `429 Too Many Requests` Responses
1. Confirm `TRUST_PROXY_HEADERS` matches your reverse-proxy topology (if `false`, all proxied traffic shares the proxy IP).
2. Inspect `api_rate_limit_buckets` by `route_group` (`auth_login`, `ticket_create`, `attachment_upload`, `diagnostic_submit`, `notifications_write`).
3. Adjust `RATE_LIMIT_*` environment variables only after verifying traffic legitimacy.

### 4. Storage Unavailable or Reconciliation Discrepancy
1. Run `python -m app.storage.reconciliation --verify-checksums` (read-only).
2. Check filesystem permissions (`0o750`) and disk free space on `ATTACHMENT_LOCAL_ROOT`.
3. Do not delete orphaned files until confirming whether a restore or backup discrepancy occurred.
