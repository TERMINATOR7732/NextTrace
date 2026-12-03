# NextTrace Authentication Security

## 1. Password Hashing (Argon2id)

- **Library:** `argon2-cffi` (`Type.ID`).
- **Default Parameters (`app/core/config.py`):**
  - `ARGON2_TIME_COST=3`
  - `ARGON2_MEMORY_COST_KIB=65536` (64 MiB)
  - `ARGON2_PARALLELISM=1`
  - `hash_len=32`, `salt_len=16`
- **Password Policy:** Minimum `12` characters, maximum `128` characters (configurable), allowing passphrases without arbitrary symbol rules and rejecting oversized inputs instead of truncating silently.
- **Rehash & Failure Safety:** Malformed hashes fail safely (`(False, False)`) without weak fallbacks; valid logins against older parameter hashes trigger automatic re-hashing.

## 2. Session & Cookie Security

- **Opaque CSPRNG Tokens:** `secrets.token_urlsafe(32)` (256 bits). Only the SHA-256 hex digest (`token_hash`) is persisted in `user_sessions`.
- **Bounded Lifetimes:** Default `1800s` (30 min) sliding idle timeout and `28800s` (8 hr) hard absolute timeout (`idle_expires_at` never exceeds `absolute_expires_at`).
- **Cookie Flags:** `HttpOnly=True`, `SameSite=Lax` (configurable), `Path=/`, `Secure=True` enforced in `staging` and `production` (`Settings` rejects `SESSION_COOKIE_SECURE=false` in `staging`/`production`).

## 3. CSRF Threat Model & Controls

- Cookie-authenticated state-changing endpoints (`POST /api/v1/auth/logout` and future mutating routes) require `require_csrf_for_session`:
  1. `Origin` / `Referer` header validation against `CORS_ORIGINS` and request origin.
  2. Constant-time (`hmac.compare_digest`) validation of `X-CSRF-Token` derived as `HMAC-SHA256(AUTH_CSRF_SECRET, "{session_id}:{csrf_nonce}")`.
- Tokens cannot be reused across different sessions, and `AUTH_CSRF_SECRET` must be at least 32 characters in `staging`/`production`.
- **Login Exemption:** `POST /api/v1/auth/login` cannot require a pre-existing session-bound CSRF token because no session exists before login, but still enforces `Origin`/`Referer` validation when those headers are present.

## 4. Login Throttling & Proxy IP Trust

- Failed logins increment durable PostgreSQL buckets (`auth_login_attempts`) keyed by `SHA-256(email)` (`account`) and `SHA-256(client_ip)` (`ip`) with temporary cooldowns (`LOGIN_LOCKOUT_SECONDS=300`) and bounded retention (`LOGIN_ATTEMPT_RETENTION_SECONDS=86400`), preventing permanent account lockouts.
- `TRUST_PROXY_HEADERS` defaults to `false`: `X-Forwarded-For` is ignored unless explicitly enabled behind a trusted reverse proxy (in which case the rightmost proxy-appended IP is read).

## 5. Known Limitations

- Live PostgreSQL execution of migration `20261203_0003` remains unverified locally until PostgreSQL is available.
- `AUTH_CSRF_SECRET` falls back to an ephemeral process-local secret in `development`/`test` if unset (meaning dev server restarts invalidate prior dev CSRF tokens unless `AUTH_CSRF_SECRET` is configured in `.env`).
