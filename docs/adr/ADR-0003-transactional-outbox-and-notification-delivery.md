# ADR-0003: Transactional Outbox & Provider-Independent Notification Delivery

- **Status**: Accepted
- **Date**: 2026-12-07
- **Milestone**: M12 — Notification & Communication Engine

## Context

NextTrace needs reliable customer and internal notifications for tickets, SLAs, escalations, incidents, and knowledge reviews without adding external queue brokers (Redis/Celery/Kafka), paid email APIs, or blocking domain transactions on network delivery.

## Decision

1. **PostgreSQL Transactional Outbox**: Persist `NotificationOutbox` rows atomically inside the caller's database transaction (guarded by a `SAVEPOINT` so notification failures cannot abort ticket/incident mutations).
2. **Idempotent Multi-Worker Delivery**: Claim due rows using `FOR UPDATE SKIP LOCKED`, processing leases, expired lease reclamation, and unique `(recipient_user_id, channel, idempotency_key)` constraints on both `notification_outbox` and `notifications`.
3. **Provider Abstraction & Safe Email Defaults**: Deliver in-app notifications directly to `notifications`; keep external email disabled by default (`notification_email_enabled = False`, `notification_email_provider = "disabled"`), offering `local_dev` and standard-library `smtp` providers that record `accepted` rather than claiming inbox delivery.
4. **Minimal Payloads & Re-Checked Authorization**: Store only sanitized summaries and resource references; re-verify recipient status and tenant/grant authorization both at delivery time and when opening notifications.

## Consequences

- Zero extra queue infrastructure required; PostgreSQL remains the authoritative queue store.
- Worker crashes or transient SMTP timeouts recover automatically via bounded exponential backoff and lease reclamation.
- Sensitive internal notes, evidence, and ticket descriptions never leak into notification payloads or logs.
