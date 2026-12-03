# NextTrace Ticket Schema (M02)

## 1. Overview

Migration `20261203_0005` (`m02_customer_tickets`, revising `20261203_0004`) introduces the tenant-owned customer support ticket tables:

- `tickets`
- `customer_ticket_events`

Both tables enforce explicit `organization_id` ownership (`ON DELETE RESTRICT`) and PostgreSQL `ENABLE` + `FORCE ROW LEVEL SECURITY` scoped by `app.current_organization_id`.

## 2. `tickets` Table

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | Server-generated UUID |
| `organization_id` | `UUID` | FK -> `organizations.id` (`RESTRICT`), `NOT NULL` | Authoritative tenant boundary |
| `reference` | `VARCHAR(32)` | `UNIQUE`, `NOT NULL` | Non-sequential `NT-<HEX>` reference |
| `title` | `VARCHAR(200)` | `NOT NULL` | Short summary |
| `description` | `TEXT` | `NOT NULL` | Customer problem description |
| `product_service` | `VARCHAR(120)` | `NOT NULL` | Affected product or service |
| `category` | `VARCHAR(32)` | `CHECK`, `NOT NULL` | `bug`, `configuration`, `performance`, `security`, `integration`, `question` |
| `impact` | `VARCHAR(32)` | `CHECK`, `NOT NULL` | `low`, `medium`, `high`, `critical` |
| `status` | `VARCHAR(32)` | `CHECK`, `NOT NULL`, default `'new'` | `new`, `open`, `in_progress`, `waiting_on_customer`, `resolved`, `closed` |
| `created_by_user_id` | `UUID` | FK -> `users.id` (`RESTRICT`), `NOT NULL` | Creator user ID (never exposed on customer DTOs) |
| `assigned_engineer_user_id` | `UUID` | FK -> `users.id` (`SET NULL`), nullable | Only active internal engineer `display_name` is exposed |
| `resolved_at` | `TIMESTAMPTZ` | nullable | Resolution timestamp |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL` | UTC timestamps |

Indexes:
- `ix_tickets_org_created_at (organization_id, created_at)`
- `ix_tickets_org_status_created_at (organization_id, status, created_at)`
- `ix_tickets_assigned_engineer (assigned_engineer_user_id)`

## 3. `customer_ticket_events` Table

Append-only customer-visible lifecycle audit events (structurally isolated from any future internal investigation notes table).

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | Server-generated UUID |
| `organization_id` | `UUID` | FK -> `organizations.id` (`RESTRICT`), `NOT NULL` | Tenant boundary |
| `ticket_id` | `UUID` | FK -> `tickets.id` (`CASCADE`), `NOT NULL` | Parent ticket |
| `actor_user_id` | `UUID` | FK -> `users.id` (`RESTRICT`), `NOT NULL` | Actor who triggered the event |
| `event_type` | `VARCHAR(64)` | `CHECK`, `NOT NULL` | `ticket_created`, `status_changed` |
| `summary` | `VARCHAR(500)` | `NOT NULL` | Customer-safe event summary |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` | UTC timestamp |
