# Authentication & Session Database Schema

## 1. Overview (Migration `20261203_0003`)

M01.2 adds four tables in `apps/api/migrations/versions/20261203_0003_m01_2_auth_sessions.py` (revising M01.1 `20261203_0002`).

## 2. Tables & Constraints

| Table | Purpose | Key Constraints & Indexes |
|---|---|---|
| `user_credentials` | One Argon2id password hash per user | `uq_user_credentials_user_id`, FK `users.id` (`ON DELETE RESTRICT`) |
| `user_sessions` | Opaque session state (no raw tokens) | `uq_user_sessions_token_hash`, FK `users.id` (`ON DELETE RESTRICT`), indexes on `user_id`, `idle_expires_at`, `absolute_expires_at` |
| `auth_login_attempts` | Durable throttling buckets with retention | `uq_auth_login_attempts_bucket_key`, `scope IN ('account', 'ip')`, `failed_count >= 0`, index on `expires_at` |
| `auth_audit_events` | Append-only auth audit trail | `outcome IN ('success', 'failure')`, FKs (`ON DELETE SET NULL`), indexes on `user_id`, `session_id`, `created_at` |
