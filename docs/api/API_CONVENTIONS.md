# NextTrace API Conventions

## 1. Versioning and Routing

- All API endpoints live under `/api/v1` (configurable via `API_V1_PREFIX`).
- Foundation endpoints implemented in M00:
  - `GET /api/v1/health` — Process liveness check (`200 OK`). Must never expose environment variables, credentials, filesystem paths, or stack traces.
  - `GET /api/v1/ready` — Dependency readiness check (`200 OK` when ready, `503 Service Unavailable` when PostgreSQL is unconfigured or unreachable).
- Authentication & Session endpoints (M01.2 / M02):
  - `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me` (includes active `organizations` list for customer accounts), `GET /api/v1/auth/csrf`.
- Customer Ticket endpoints (M02):
  - `POST /api/v1/organizations/{organization_id}/tickets` (`201 Created`, CSRF + `customer.tickets.create`, `extra="forbid"`).
  - `GET /api/v1/organizations/{organization_id}/tickets` (`200 OK`, paginated list with optional `status` filter, `limit`, `offset`).
  - `GET /api/v1/organizations/{organization_id}/tickets/{ticket_id}` (`200 OK`, `404` for unknown or cross-org tickets; customer-safe DTO).
- Internal Support Ticket & Workbench endpoints (M03–M04, requires `AccountType.INTERNAL` + active `OrganizationSupportGrant` scope):
  - `GET /api/v1/internal/workbench/summary` (`support.tickets.read`) — server-computed queue counts (`my_queue_count`, `team_queue_count`, `unassigned_count`, `waiting_on_customer_count`, `recently_updated_24h_count`) strictly within active support grants.
  - `GET /api/v1/internal/assignees` (`support.tickets.manage`) — active internal PSEs/Managers eligible for assignment.
  - `GET /api/v1/internal/tickets` (`support.tickets.read`) — paginated queue across active granted organizations with `view` (`my_queue`, `team_queue`, `unassigned`, `waiting_on_customer`, `recently_updated`), `organization_id`, `status`, `priority`, `assigned_engineer_user_id`, `unassigned_only`, `product_service`, `updated_since`, and `search` filters (ordered deterministically by `updated_at DESC, created_at DESC, id DESC`).
  - `GET /api/v1/internal/tickets/{ticket_id}` (`support.tickets.read`) — internal workspace detail (`404` for unknown or out-of-scope orgs, `403` when user has no active grants), including bounded `messages`/`activity` and `customer_replies_count`/`internal_notes_count`.
  - `PATCH /api/v1/internal/tickets/{ticket_id}/assignment` (CSRF + `support.tickets.manage`) — assign/unassign active internal support engineer.
  - `PATCH /api/v1/internal/tickets/{ticket_id}/status` (CSRF + `support.tickets.manage`) — validated workflow state transition (`closed -> open` requires `support_manager`).
  - `PATCH /api/v1/internal/tickets/{ticket_id}/priority` (CSRF + `support.tickets.manage`) — update triage priority.
  - `POST /api/v1/internal/tickets/{ticket_id}/messages` (CSRF + `support.tickets.manage`, plus `support.internal_notes.read` for `internal_note`).
  - `GET /api/v1/internal/tickets/{ticket_id}/activity` (`support.tickets.read`, internal events filtered by `support.internal_notes.read`).
  - `GET /api/v1/internal/tickets/{ticket_id}/evidence` (`support.tickets.read` + `support.internal_notes.read`) — paginated internal-only evidence list.
  - `POST /api/v1/internal/tickets/{ticket_id}/evidence` (CSRF + `support.tickets.manage` + `support.internal_notes.read`) — create redacted internal-only evidence and `evidence_added` audit event.
  - `GET /api/v1/internal/tickets/{ticket_id}/evidence/{evidence_id}` (`support.tickets.read` + `support.internal_notes.read`) — fetch single evidence scoped by ticket and organization.
  - `PATCH /api/v1/internal/tickets/{ticket_id}/evidence/{evidence_id}` (CSRF + `support.tickets.manage` + `support.internal_notes.read`) — update classification/content and append `evidence_updated` audit event.
  - `GET /api/v1/internal/tickets/{ticket_id}/timeline` (`support.tickets.read`) — paginated chronological investigation & audit timeline (`is_system_event` distinguishes system events).

## 2. Request Tracing

- Every HTTP request passes through `RequestContextMiddleware`.
- Clients may supply a safe `X-Correlation-ID` header (`[A-Za-z0-9._-]{8,64}`); otherwise the backend generates a UUIDv4.
- The resolved `X-Correlation-ID` is echoed in every response header and attached to structured JSON server logs.

## 3. Error Response Envelope

HTTP exceptions, validation errors, and unexpected server errors share one consistent JSON structure:

```json
{
  "error": {
    "code": "HTTP_404",
    "message": "Not Found",
    "correlation_id": "req-trace-12345678"
  }
}
```

Internal tracebacks and filesystem paths are never included in API error responses.
