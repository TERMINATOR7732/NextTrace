# Health, Readiness & Dependency Monitoring

## Implementation Status

- **Implemented and tested:** Process liveness (`GET /api/v1/health`), PostgreSQL readiness (`GET /api/v1/ready`), and Platform Admin operational diagnostics (`GET /api/v1/internal/operations/health`) with strict RBAC enforcement (`401` unauthenticated, `403` for customers and non-admin internal roles).
- **Implemented but not tested against a live external service:** S3 storage availability check against a live S3 provider.
- **Documented future operational recommendations:** External uptime probes alerting on `/api/v1/ready` (`503`) and `workers[*].is_stale == true` via an external monitoring collector.

## Endpoints

### 1. Liveness: `GET /api/v1/health`
- Confirms the FastAPI/Uvicorn process is alive and serving HTTP requests.
- **Does not** query PostgreSQL or storage.
- Returns `200 OK` with `{"status": "ok", "service": "NextTrace"}` and `Cache-Control: no-store`.

### 2. Readiness: `GET /api/v1/ready`
- Executes a lightweight `SELECT 1` probe against PostgreSQL.
- Returns `200 OK` (`status: "ready"`) when PostgreSQL is reachable.
- Returns `503 Service Unavailable` (`status: "not_ready"`) when PostgreSQL is unconfigured or unreachable.
- **Never** exposes connection strings, credentials, hostnames, or exception stack traces.

### 3. Operational Diagnostics: `GET /api/v1/internal/operations/health`
- Requires `RoleKey.PLATFORM_ADMIN` (`require_global_role(RoleKey.PLATFORM_ADMIN)`).
- Returns:
  - `database`: connectivity status (`ok` / `not_configured` / `unavailable`).
  - `storage`: provider (`local` / `s3`) and availability status (`ok` / `not_configured` / `unavailable`).
  - `workers`: rows from `worker_heartbeats` including `status`, `worker_version`, `heartbeat_age_seconds`, `is_stale`, `last_success_at`, `last_failure_at`, `consecutive_failures`, `last_error_code`, and `last_stats`.
  - `notifications_queue`: `pending_count`, `processing_count`, `delivered_count`, `failed_count`, and `expired_leases`.
  - `sla_scheduler`: `active_instances`, `breached_instances`, and `unacknowledged_escalations`.
  - `config_posture`: non-secret security posture flags from `Settings.safe_diagnostics_summary()`.
