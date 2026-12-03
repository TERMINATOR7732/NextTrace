# NextTrace Authentication Architecture

## 1. Implementation Status (M01.2)

| Capability | Status | Notes |
|---|---|---|
| Argon2id password credentials (`user_credentials`) | **Implemented (M01.2)** | Separate from `users`, explicit parameters, rehash detection |
| Opaque server-managed sessions (`user_sessions`) | **Implemented (M01.2)** | CSPRNG tokens (`secrets.token_urlsafe(32)`), SHA-256 hash stored |
| Secure HttpOnly session cookies | **Implemented (M01.2)** | `HttpOnly`, `SameSite=Lax`, `Secure=True` enforced in staging/production |
| Session-bound CSRF protection | **Implemented (M01.2)** | `GET /api/v1/auth/csrf` + `X-CSRF-Token` + Origin/Referer checks |
| Durable DB-backed login throttling (`auth_login_attempts`) | **Implemented (M01.2)** | Account + IP buckets, temporary cooldown, bounded retention |
| Authentication audit events (`auth_audit_events`) | **Implemented (M01.2)** | Append-only events with correlation ID, zero secrets |
| Authentication API & FastAPI dependency | **Implemented (M01.2)** | `/api/v1/auth/{login,logout,me,csrf}` + `get_current_auth_context` |
| RBAC enforcement & tenant context middleware | **Planned (M01.3+)** | Not implemented in M01.2 |
| Public registration / password reset / MFA / SSO | **Deferred** | Out of scope for M01.2 |

## 2. Authentication Lifecycle

1. **Login (`POST /api/v1/auth/login`):**
   - Validates `Origin`/`Referer` if present against explicit CORS origins.
   - Normalizes email using M01.1 conventions and enforces durable account + IP throttling.
   - Verifies Argon2id hash (running a dummy Argon2id verification on unknown users to equalize timing).
   - Rejects suspended/disabled users with uniform `401` (`"Invalid email or password"`).
   - Upgrades stored hash automatically if Argon2id parameters increased.
   - Revokes any prior session held by the browser cookie (session rotation).
   - Issues a 256-bit opaque token in an `HttpOnly` cookie and records `login_succeeded`.
2. **Protected Request (`get_current_auth_context`):**
   - Extracts raw token from the configured cookie, hashes with SHA-256, and validates `revoked_at`, `absolute_expires_at`, `idle_expires_at`, and `user.is_active`.
   - Advances `last_seen_at` and sliding `idle_expires_at` (capped at `absolute_expires_at`).
3. **CSRF Retrieval (`GET /api/v1/auth/csrf`):**
   - Requires a valid session cookie and returns a session-bound HMAC-SHA256 token with `Cache-Control: no-store`.
4. **Logout (`POST /api/v1/auth/logout`):**
   - Requires valid session + `require_csrf_for_session` (`X-CSRF-Token` + Origin/Referer).
   - Revokes the server session (`revocation_reason="user_logout"`), deletes the cookie with matching attributes, and records `logout`.

## 3. Future RBAC Integration Points (M01.3+)

M01.3+ authorization dependencies will compose directly on top of `get_current_auth_context` by reading `auth_context.user` (`account_type`, `id`) to resolve `UserGlobalRole` (for internal staff) or verified active `OrganizationMembership` (for customer users).
