# ADR-003: Custom FastAPI Authentication Architecture

- **Status:** Approved (Implementation Deferred to M01)
- **Date:** 2026-12-03
- **Milestone:** M00

## 1. Context

NextTrace requires strict separation between external customer organization users and internal PSE/platform personnel, server-side session revocation, organization-aware authorization, and zero dependency on paid third-party identity SaaS providers during early milestones.

## 2. Decision

**Approved decision:** Implement **custom authentication directly inside `apps/api`** in M01 using **Argon2id** password hashing, **server-managed opaque sessions** stored in PostgreSQL, `HttpOnly`/`Secure` cookies, CSRF protection, and RBAC with resource-level authorization.

## 3. Alternatives Considered

1. **Managed Auth SaaS (Auth0, Clerk, etc.):** Rejected due to vendor lock-in, recurring per-MAU cost risks, and friction synchronizing custom multi-tenant internal PSE vs. customer organization policies.
2. **Stateless Short-Lived JWTs Only:** Rejected as primary browser session mechanism because immediate session revocation, privilege downgrade enforcement, and strict server-side auditability are harder without server-side session state.

## 4. Consequences

- **Positive:** Full control over session revocation, zero third-party auth cost, unified PostgreSQL audit trail, and portable deployment.
- **Negative:** Engineering team owns security-critical auth flows (password reset, CSRF, rate limiting, cookie security), requiring thorough security review and automated adversarial tests in M01.

## 5. Unresolved Considerations (Requires Evaluation in M01)

- **MFA / WebAuthn / Enterprise SSO [Recommendation — Requires Evaluation]:** Evaluate TOTP/WebAuthn for internal PSEs and optional OIDC/SAML enterprise SSO for large customer organizations in post-M01 milestones.
- **Rate Limiting Storage:** Evaluate PostgreSQL-backed vs. in-process vs. edge rate limiting for login throttling in M01 based on chosen backend hosting topology.
