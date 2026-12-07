# Notification Delivery, Retry & Worker Operations (M12)

## Outbox Lifecycle States

- `pending`: Newly enqueued alongside domain transaction.
- `processing`: Claimed by a worker with `lease_owner` and `lease_expires_at`.
- `delivered`: In-app notification persisted or email accepted by configured provider.
- `failed`: Transient provider failure or expired worker lease; scheduled for retry.
- `cancelled`: Recipient deactivated, lost org/grant eligibility, or disabled preference before delivery.
- `permanently_failed`: Exhausted `max_attempts` (default `5`).

## Delivery Outcome Semantics

- **`delivered`** (in-app): Row committed to `notifications` table and readable by the recipient.
- **`accepted`** (email — `local_email_dev` or `smtp`): Local dev provider recorded the attempt, or the SMTP server accepted the message for relay. **NextTrace does not claim end-user inbox delivery based on SMTP acceptance.**
- **`failed`**: Timeout, connection error, auth failure, or SMTP rejection; classified into safe error codes (`smtp_timeout`, `smtp_auth_failed`, `smtp_connect_failed`, `smtp_send_failed`) without logging bodies or credentials.

## Retry & Backoff Policy

- Exponential backoff per attempt: `min(3600, 30 * 2^(attempt - 1))` seconds (`30s`, `60s`, `120s`, `240s`, ... capped at `1h`).
- After `attempt_count >= max_attempts`, outbox rows transition to `permanently_failed`.

## Worker Command & Recovery

```bash
python -m app.workers.notification_worker --once
python -m app.workers.notification_worker --batch-size 50 --interval-seconds 15 --lease-seconds 60
```

- Supports multi-worker concurrency via PostgreSQL `FOR UPDATE SKIP LOCKED` on claim and lease reclamation (verified against PostgreSQL 16 in `test_pg_outbox_for_update_skip_locked_and_lease_recovery`; see [CONCURRENCY_VERIFICATION.md](../database/CONCURRENCY_VERIFICATION.md)).
- Expired leases (`delivery_state = 'processing' AND lease_expires_at <= now`) are reclaimed by `reclaim_expired_leases` as `failed` (`last_error_code = 'worker_lease_expired'`) and retried safely with idempotency keys (`uq_notifications_recipient_channel_idempotency`).
- Handles `SIGINT` / `SIGTERM` gracefully.
