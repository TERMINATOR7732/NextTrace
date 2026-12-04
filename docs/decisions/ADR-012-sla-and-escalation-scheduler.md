# ADR-012: Database-Backed SLA & Escalation Scheduler (M08)

- **Status:** Accepted
- **Date:** 2026-12-04
- **Milestone:** M08 — SLA, Response Targets & Escalation Engine

## Decision

Use a bounded, database-backed polling worker (`app.workers.sla_scheduler.SlaSchedulerWorker`) integrated with PostgreSQL `FOR UPDATE SKIP LOCKED` and a `UNIQUE (ticket_sla_instance_id, escalation_level_id)` constraint on `ticket_escalations`, rather than introducing Redis, Celery, or external message brokers.

## Consequences

- Zero new infrastructure dependencies.
- Safe concurrent worker execution without duplicate escalations.
- Recoverable after process restarts because all SLA deadlines, pause state, and escalation triggers are persisted in PostgreSQL.
