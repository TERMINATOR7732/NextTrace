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
