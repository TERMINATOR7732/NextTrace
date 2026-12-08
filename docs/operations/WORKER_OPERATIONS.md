# Background Worker Operations

## Implementation Status

- **Implemented and tested:** Shared worker lifecycle (`app/workers/lifecycle.py`), `NotificationOutboxWorker` (`python -m app.workers.notification_worker`), `SlaSchedulerWorker` (`python -m app.workers.sla_scheduler`), persistent `worker_heartbeats` tracking, non-overlapping in-process execution lock, `SIGINT`/`SIGTERM` graceful shutdown, transient `SQLAlchemyError` recovery, and exit code `2` on fatal configuration/startup errors. Tested against SQLite and PostgreSQL 16.
- **Implemented but not tested against a live external service:** Multi-host process supervision (systemd/container orchestrator restart policies) and live SMTP dispatch from `NotificationOutboxWorker`.
- **Documented future operational recommendations:** Run workers as separate supervised processes using the owner/worker PostgreSQL role (`BYPASSRLS` or dedicated worker privileges) with `WORKER_SHUTDOWN_GRACE_SECONDS=15` and process supervisor `TimeoutStopSec >= 30`.

## Running the Workers

```bash
# Notification outbox delivery worker
python -m app.workers.notification_worker
python -m app.workers.notification_worker --once --batch-size 50

# SLA & escalation scheduler worker
python -m app.workers.sla_scheduler
python -m app.workers.sla_scheduler --once --batch-size 100
```

## Lifecycle & Failure Behavior

1. **Startup:** Validates `Settings` and `DATABASE_URL`. Missing or invalid configuration exits immediately with exit code `2` and structured error output.
2. **Heartbeat Tracking:** Records `starting`, `running`, `degraded`, `stopping`, and `stopped` states in `worker_heartbeats` along with `worker_instance_id`, `worker_version`, `last_success_at`, `last_failure_at`, `consecutive_failures`, and safe `last_error_code`.
3. **Non-Overlapping Execution:** `WorkerLoopRunner.execute_non_overlapping()` uses a non-blocking `threading.Lock` so overlapping invocations in the same process are skipped safely (`{"skipped_overlap": 1}`).
4. **Database Concurrency Guarantees:** Preserves PostgreSQL `FOR UPDATE SKIP LOCKED`, notification outbox lease recovery, and idempotency keys.
5. **Transient DB Recovery:** `OperationalError`/`InterfaceError` is classified as `database_transient` without logging DSNs/credentials; the worker records a `degraded` heartbeat and retries on the next poll interval.
6. **Graceful Shutdown:** `SIGINT`/`SIGTERM` sets `stop_event`, waits up to `WORKER_SHUTDOWN_GRACE_SECONDS` for any active cycle to finish, updates `worker_heartbeats.status = 'stopped'`, and disposes the SQLAlchemy engine cleanly.
