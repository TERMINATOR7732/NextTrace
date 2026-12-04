# NextTrace Ticket Schema (M02–M03)

## 1. Overview

- Migration `20261203_0005` (`m02_customer_tickets`) introduces `tickets` and `customer_ticket_events`.
- Migration `20261203_0006` (`m03_internal_ticket_workflow`) adds `tickets.priority`, `ticket_messages`, `ticket_activity_events`, and `ENABLE` + `FORCE ROW LEVEL SECURITY` policies.
- Migration `20261204_0007` (`m04_workbench_indexes`) adds composite indexes on `tickets` (`ix_tickets_org_updated_at`, `ix_tickets_org_assignee_updated_at`, `ix_tickets_org_product_updated_at`) supporting M04 workbench queue views and filters.
- Migration `20261204_0008` (`m05_investigation_evidence`) adds `investigation_evidence` with `ENABLE` + `FORCE ROW LEVEL SECURITY` and extends `ticket_activity_events` with `evidence_added` and `evidence_updated`.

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
| `impact` | `VARCHAR(32)` | `CHECK`, `NOT NULL` | Customer-reported impact (`low`, `medium`, `high`, `critical`) |
| `status` | `VARCHAR(32)` | `CHECK`, `NOT NULL`, default `'new'` | `new`, `open`, `in_progress`, `waiting_on_customer`, `resolved`, `closed` |
| `priority` | `VARCHAR(32)` | `CHECK`, `NOT NULL`, default `'normal'` | Internal engineering triage priority (`low`, `normal`, `high`, `urgent`) |
| `created_by_user_id` | `UUID` | FK -> `users.id` (`RESTRICT`), `NOT NULL` | Creator user ID (never exposed on customer DTOs) |
| `assigned_engineer_user_id` | `UUID` | FK -> `users.id` (`SET NULL`), nullable | Only active internal engineer `display_name` is exposed to customers |
| `resolved_at` | `TIMESTAMPTZ` | nullable | Resolution timestamp |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL` | UTC timestamps |

## 3. Ticket State Transition Matrix

| From Status | Allowed Target Statuses | Authorization / Notes |
|---|---|---|
| `new` | `open` | `support.tickets.manage` |
| `open` | `in_progress` | `support.tickets.manage` |
| `in_progress` | `waiting_on_customer`, `resolved` | `support.tickets.manage` |
| `waiting_on_customer` | `in_progress`, `resolved` | `support.tickets.manage` |
| `resolved` | `open`, `closed` | `support.tickets.manage` (`open` records `ticket_reopened`) |
| `closed` | `open` | **Support Manager only** (`RoleKey.SUPPORT_MANAGER`) |

## 4. Assignment Rules

- Target must be an active `AccountType.INTERNAL` user holding `product_support_engineer` or `support_manager`.
- Customer accounts, inactive/disabled users, and non-support global roles are rejected (`422`).
- Assignment and reassignment record `ticket_assigned` / `ticket_reassigned` events (`internal_only`).

## 5. Message Visibility Model (`ticket_messages`)

- `internal_note`: Visible and writable only by authorized internal staff holding `support.internal_notes.read`; never serialized in customer APIs.
- `customer_reply`: Visible to authorized internal staff and to the owning customer organization on `CustomerTicketDetail.customer_replies` (without staff user IDs).

## 6. Activity Event Model (`ticket_activity_events`)

- Append-only history recording `ticket_created`, `ticket_assigned`, `ticket_reassigned`, `status_changed`, `priority_changed`, `internal_note_added`, `customer_reply_added`, `ticket_resolved`, `ticket_reopened`, and `ticket_closed`.
- Classified as `internal_only` or `customer_visible`; `internal_only` events are excluded unless `support.internal_notes.read` is held.

## 7. Investigation Evidence (`investigation_evidence`, M05)

- **Scope & Visibility:** Strictly `internal_only`; never serialized on customer ticket DTOs.
- **Categories:** `observation`, `error_message`, `configuration_detail`, `api_summary`, `log_excerpt`, `reproduction_step`, `environment_detail`, `external_reference`.
- **Classifications:** `relevant`, `inconclusive`, `needs_follow_up`.
- **Redaction & Size Limits:** `title` (<= 200 chars), `description` (<= 2000 chars), `content` (<= 16,384 chars), `source_reference` (<= 256 chars), and `metadata_json` (<= 20 entries) are sanitized using `redact_sensitive_text` before persistence.
- **Binary Attachment Limitation:** M05 supports structured metadata and sanitized text evidence only; binary file uploads and object-storage attachments are deferred to a later milestone.

## 8. RLS Coverage & Known Test Limitations

- `tickets`, `customer_ticket_events`, `ticket_messages`, `ticket_activity_events`, and `investigation_evidence` all enforce `ENABLE` + `FORCE ROW LEVEL SECURITY` using `app.current_organization_id` in both `USING` and `WITH CHECK`.
- **Known Limitation:** Live PostgreSQL execution of `@pytest.mark.integration` tests (`test_database.py`) remains blocked on workstations without PostgreSQL/Docker; offline Alembic SQL generation is verified, while live PostgreSQL RLS runtime behavior requires a PostgreSQL 16+ instance (`TEST_DATABASE_URL`).
