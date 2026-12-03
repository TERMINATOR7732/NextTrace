# Security Module (M00 Conventions Only)

Authentication, authorization, and session management are intentionally **out of scope** for M00.

## Implemented in M00

- Explicit CORS configuration (`cors.py`) that rejects wildcard `*` origins in `staging` and `production`.
- Baseline HTTP security headers and correlation ID propagation in `app/core/middleware.py`.
- Credential redaction in structured logs (`app/core/logging.py`).

## Planned for M01+

- Argon2id password hashing
- Server-managed sessions with `HttpOnly`, `Secure`, `SameSite` cookies
- CSRF protection, login throttling, and session revocation
- RBAC and resource-level tenant isolation

See [SECURITY_MODEL.md](../../../../docs/security/SECURITY_MODEL.md) and [TENANT_ISOLATION.md](../../../../docs/security/TENANT_ISOLATION.md).
