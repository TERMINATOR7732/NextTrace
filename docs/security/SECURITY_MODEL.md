# NextTrace Security Model

## 1. Security Posture in M00

M00 establishes foundational security hygiene (secrets isolation, strict CORS validation, structured log redaction, safe error envelopes, and security response headers) while explicitly deferring authentication and authorization implementation to **M01**.

## 2. Secrets Handling

- **Zero Committed Secrets:** `.env` and `.env.*` (except `.env.example`) are excluded via `.gitignore` and verified in CI.
- **Placeholder Examples Only:** `.env.example` and `docker-compose.dev.yml` contain no real passwords, API keys, or session secrets.
- **Log Redaction:** `app/core/logging.py` masks PostgreSQL connection passwords and `Bearer` tokens before emitting JSON logs.
- **No Error Leakage:** `app/core/exceptions.py` returns a uniform error envelope containing `code`, safe `message`, and `correlation_id` without stack traces, filesystem paths, or environment values.

## 3. Transport and CORS Policy

- Production deployments must terminate TLS at the edge/proxy and serve both frontend and backend exclusively over HTTPS.
- `CORS_ORIGINS` requires explicit origin URLs in `staging` and `production`; wildcard `*` is rejected by `Settings` validation (`app/core/config.py`).
- Baseline HTTP hardening headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`) are attached to all API responses.

## 4. Future Authentication Requirements (M01)

When authentication is introduced in M01, it must implement:

1. **Custom FastAPI Authentication:** No third-party hosted auth dependency lock-in; full control over session lifecycle and tenant bindings.
2. **Argon2id Password Hashing:** Using memory-hard parameters appropriate for production authentication.
3. **Server-Managed Sessions:** Opaque high-entropy session identifiers stored server-side (hashed at rest in PostgreSQL), transmitted via `HttpOnly`, `Secure`, `SameSite=Lax` (or `Strict` where appropriate) cookies.
4. **Session Revocation:** Immediate server-side invalidation on logout, password reset, privilege change, or administrative revocation.
5. **CSRF Protection:** Synchronizer/double-submit or custom-header verification for state-changing cookie-authenticated requests.
6. **Login Throttling:** Rate limiting and progressive backoff on failed authentication attempts without exposing account existence.
7. **Password Reset Security:** Short-lived, single-use, hashed reset tokens invalidating active sessions upon completion.

## 5. Authorization & Audit Requirements (M01.3+ / M01.4)

- **RBAC Enforcement (Implemented in M01.3):** Authoritative database resolution of global internal roles (`user_global_roles`) and organization-scoped customer roles (`organization_memberships`) via `app/authorization/`. Role-scope boundaries, active account/membership/organization checks, and `authz_denied` auditing are enforced on the backend.
- **Tenant Isolation Hardening (Implemented in M01.4; Extended in M02; Live Postgres RLS Pending DB):** `TenantContext` (`app/tenancy/`), explicit time-bounded `OrganizationSupportGrant`s for internal PSEs, `TenantScopedRepository` query enforcement, and PostgreSQL `FORCE ROW LEVEL SECURITY` migrations (`20261203_0004` and `20261203_0005`, offline SQL verified; live PostgreSQL execution pending local/staging DB).
- **Customer Portal & DTO Isolation (Implemented in M02):** Customer ticket endpoints (`POST/GET /api/v1/organizations/{organization_id}/tickets`) enforce `require_csrf_for_session`, `require_tenant_permission`, `extra="forbid"` request schemas, and customer-safe response schemas (`CustomerTicketSummary`, `CustomerTicketDetail`) that omit staff identifiers and internal notes.
- **Internal Ticket Workflow & Visibility Separation (Implemented in M03):** Internal endpoints (`/api/v1/internal/tickets/*`) require `AccountType.INTERNAL`, explicit RBAC permissions (`support.tickets.read`, `support.tickets.manage`, `support.internal_notes.read`), active `OrganizationSupportGrant` scope, CSRF verification on mutations, validated status transitions, and strict separation of `internal_note` vs `customer_reply` messages and `internal_only` vs `customer_visible` activity events.
- **PSE Workbench Queue Scoping (Implemented in M04):** Workbench summary (`/api/v1/internal/workbench/summary`) and queue views (`my_queue`, `team_queue`, `unassigned`, `waiting_on_customer`, `recently_updated`) derive actor identity strictly from the authenticated session (`my_queue` ignores browser-supplied assignee IDs) and filter every query by active `OrganizationSupportGrant`s.
- **Investigation Evidence & Audit Timeline (Implemented in M05):** Evidence records (`investigation_evidence`) are strictly `internal_only`, gated by `support.internal_notes.read` and active `OrganizationSupportGrant`s, capped at 16,384 characters, and sanitized with `redact_sensitive_text` prior to persistence. Every evidence creation and update appends an immutable `ticket_activity_events` record.
- **Platform vs. Customer Separation:** Internal NextTrace staff permissions are modeled and enforced separately from customer organization roles.
- **Audit Trail:** Authentication and authorization denial events (`login_*`, `logout`, `session_*`, `authz_denied`) write append-only records to `auth_audit_events` with actor ID, session ID, correlation ID, and timestamp.
