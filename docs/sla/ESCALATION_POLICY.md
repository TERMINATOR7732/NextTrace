# Escalation Policy & Worker Operations (M08)

## Escalation Levels

Each `EscalationPolicy` defines ordered `EscalationLevel` rules (`level_order >= 1`):
- `sla_metric`: `first_response` or `resolution`
- `trigger_offset_minutes`: signed offset relative to the deadline (e.g., `-15` for 15 minutes before deadline, `0` at breach, `+60` one hour after breach)
- `target_type`: `assigned_pse`, `support_manager`, or `org_support_lead`

## Idempotency & Concurrency

- `evaluate_sla_and_escalations_batch` processes bounded batches (`batch_size=100`).
- On PostgreSQL, the scan uses `FOR UPDATE SKIP LOCKED` so concurrent workers do not contend on the same rows.
- `TicketEscalation` enforces `UNIQUE (ticket_sla_instance_id, escalation_level_id)` so each level triggers at most once per ticket SLA instance.

## Worker Invocation & Limitations

Run a single pass or polling loop against the configured PostgreSQL database:

```powershell
python -m app.workers.sla_scheduler --once
python -m app.workers.sla_scheduler --batch-size 100 --interval-seconds 30
```

- External email/SMS/webhook delivery is intentionally deferred beyond M08; escalations are recorded in `ticket_escalations` and surfaced in-app.
- The worker is not automatically daemonized in local dev unless explicitly started.
