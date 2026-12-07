# Notification & Communication Architecture (M12)

## Overview

NextTrace M12 implements a provider-independent, tenant-safe notification engine built around a **PostgreSQL transactional outbox** (`notification_outbox`), strict audience separation (`customer` vs `internal`), and bounded background delivery (`app/workers/notification_worker.py`).

## Separation of Concerns

1. **Domain Event Emission (`apps/api/app/services/notification.py`)**: Business services (`ticket.py`, `internal_ticket.py`, `sla_engine.py`, `sla_admin.py`, `incident.py`, `knowledge.py`) emit events inside a `SAVEPOINT` (`session.begin_nested()`) so domain writes and outbox rows commit atomically, while unexpected notification errors never roll back core ticket/incident mutations.
2. **Recipient Resolution & Policy (`apps/api/app/notifications/policy.py`)**: `EVENT_POLICY_MAP` binds each `NotificationEventType` to an `audience`, `category`, `is_mandatory`, and `is_non_essential` flag. Client-supplied recipient IDs or navigation URLs are never accepted.
3. **Templates & Safe Payloads (`apps/api/app/notifications/templates.py`)**: Versioned (`PAYLOAD_VERSION = 1`) copy builders emit bounded titles (<= 200 chars) and safe summaries (<= 500 chars) without raw ticket descriptions, internal notes, diagnostic logs, or evidence bodies. Email HTML templates escape all dynamic values via `html.escape(..., quote=True)`.
4. **Transactional Outbox & Worker (`apps/api/app/notifications/outbox.py`, `apps/api/app/workers/notification_worker.py`)**: Claims `pending` and due `failed` rows with `FOR UPDATE SKIP LOCKED` on PostgreSQL, enforces processing leases, re-verifies recipient eligibility before delivery, and records every attempt in `notification_delivery_attempts`.
5. **Delivery Providers (`apps/api/app/notifications/providers.py`)**:
   - **In-app**: Persists idempotent `Notification` rows served via `/api/v1/notifications`.
   - **Email**: Disabled by default (`notification_email_enabled=False`, `notification_email_provider="disabled"`). Supports `local_dev` (records `accepted` locally with no network calls) and standard-library `smtp` (with strict timeouts and safe error classification). Neither provider claims end-user inbox delivery; both record `accepted` upon local or SMTP server acceptance.
