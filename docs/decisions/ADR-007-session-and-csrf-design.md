# ADR-007: Server-Managed Opaque Sessions and Session-Bound HMAC CSRF

- **Status:** Approved
- **Date:** 2026-12-03
- **Milestone:** M01.2

## 1. Context

NextTrace requires immediate session revocation (logout, user suspension, session rotation), bounded idle and absolute session lifetimes, and cross-site request forgery protection across separate Vercel frontend and FastAPI backend origins without storing tokens in browser `localStorage`/`sessionStorage`.

## 2. Decision

**Approved decision:**
1. Store opaque server-managed sessions in PostgreSQL (`user_sessions`) keyed by the `SHA-256` hash of a 256-bit `secrets.token_urlsafe(32)` cookie token (`HttpOnly`, `SameSite=Lax`, `Secure=True` in staging/production).
2. Bind CSRF tokens to each session using `HMAC-SHA256(AUTH_CSRF_SECRET, "{session_id}:{csrf_nonce}")`, exposed via `GET /api/v1/auth/csrf` and verified via `X-CSRF-Token` alongside `Origin`/`Referer` validation.

## 3. Alternatives Considered

1. **Stateless JWTs in `localStorage` or Cookies:** Rejected because immediate server-side revocation on logout/suspension requires stateful session tracking anyway, and `localStorage` exposes tokens to XSS.
2. **Double-Submit Cookie CSRF (`csrf_cookie` + `X-CSRF-Token`):** Rejected because storing a readable CSRF secret in a cookie is unnecessary when an authenticated `GET /api/v1/auth/csrf` endpoint protected by CORS and Same-Origin Policy can issue a session-bound HMAC token without persisting raw CSRF secrets in the database.

## 4. Consequences

- **Positive:** Instant revocation, zero raw tokens in DB or JS memory, multi-tab compatible idempotent CSRF retrieval per session, and zero Redis dependency.
- **Negative:** Every authenticated request performs a single indexed `user_sessions` lookup and activity update in PostgreSQL.

## 5. Unresolved Considerations (Requires Evaluation in M01.3+)

- **Cross-Site Cookie Topology on Separate Hosting Domains:** When deploying frontend (`vercel.app`) and API on separate registrable domains, evaluate custom subdomains (`app.<domain>` / `api.<domain>`) vs. `SameSite=None; Secure` so first-party cookies remain reliable across modern browsers.
