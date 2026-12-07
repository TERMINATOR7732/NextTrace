# API Security Audit

## Authentication & Session Management

- **Password hashing**: Argon2id via `argon2-cffi` (`apps/api/app/security/passwords.py`) with configurable `time_cost`, `memory_cost`, and `parallelism`, plus dummy Argon2id verification on unknown accounts to equalize response timing.
- **Sessions**: Server-managed opaque tokens (`apps/api/app/services/auth.py`), stored hashed in `auth_sessions`, issued via `HttpOnly` + `SameSite` cookies (`Cache-Control: no-store`).
- **Session rotation & revocation**: `POST /api/v1/auth/login` rotates/revokes any prior session token passed by the client; `POST /api/v1/auth/logout` revokes the active session and clears the cookie.
- **Login throttling**: Client IP is hashed with HMAC-SHA256 (`apps/api/app/security/tokens.py`); throttled attempts return `429` with `Retry-After`.

## CSRF Protection

Audited all 117 registered endpoints:
- **Every cookie-authenticated mutating endpoint** (`POST`, `PUT`, `PATCH`, `DELETE`) enforces `Depends(require_csrf_for_session)`, requiring a session-bound CSRF token.
- **Exempted mutating endpoints** (by design):
  - `POST /api/v1/auth/login`: Public credential authentication.
  - `POST /api/v1/agent/enroll`: Authenticated via single-use pairing code.
  - `POST /api/v1/agent/heartbeat`, `/jobs/{job_id}/claim`, `/jobs/{job_id}/status`, `/jobs/{job_id}/result`: Authenticated via `Authorization: Bearer <agent_token>` (`require_authenticated_agent`).

## RBAC & Tenant Isolation

- Role model: `platform_admin`, `support_manager`, `pse`, `customer_admin`, `customer_user`.
- Customer routes under `/api/v1/organizations/{organization_id}/*` enforce `require_tenant_permission(...)`, binding both `TenantContext` and transaction-local PostgreSQL RLS variables.
- Internal routes enforce `require_authenticated_user` + `require_permission(...)` + active `OrganizationSupportGrant` verification (time-bounded, non-revoked, non-self-granted).
- Client-supplied `organization_id`, `assigned_engineer_user_id`, or `status` cannot escalate privileges or bypass server workflow transitions.

## Diagnostic Agent Security

- Enrollment uses short-lived single-use codes (`POST /api/v1/internal/agents/enrollment-codes`).
- Device credentials are stored hashed; revoked devices are immediately rejected.
- Agent execution only dispatches allowlisted capability IDs (`diagnostic.http_health_check`, `diagnostic.dns_lookup`, `diagnostic.tls_certificate_inspect`, `diagnostic.log_excerpt_analyze`) and fails closed (`SANDBOX_UNAVAILABLE`) when Docker is unavailable (`UnavailableSandboxProvider`).
