# Production Configuration Reference

## Implementation Status

- **Implemented and tested:** Environment mode validation (`development`, `test`, `staging`, `production`), fail-fast production checks, CORS origin validation, session cookie flags, CSRF secret entropy checks, request body size limits, security header configuration, rate-limit thresholds, and safe non-secret diagnostics (`Settings.safe_diagnostics_summary()`).
- **Implemented but not tested against a live external service:** Live S3-compatible object storage (`ATTACHMENT_STORAGE_PROVIDER=s3`) and live SMTP mail relay (`NOTIFICATION_EMAIL_PROVIDER=smtp`).
- **Documented future operational recommendations:** External secret manager injection (e.g., HashiCorp Vault, AWS Secrets Manager, or systemd `LoadCredential`) and periodic CSRF/session secret rotation runbooks.

## Environment Modes

`APP_ENV` must be one of `development`, `test`, `staging`, or `production`.

In `staging` and `production`, `Settings.validate_security_posture()` fails fast on startup if any required or insecure setting is detected:

- `DATABASE_URL` must be configured with `postgresql+psycopg://` or `postgresql://`.
- `CORS_ORIGINS` must be non-empty, must not contain `*`, and in `production` must use `https://` without `localhost`, `127.0.0.1`, or `::1`.
- `SESSION_COOKIE_SECURE` must be `true`.
- `AUTH_CSRF_SECRET` must be at least 32 characters, high-entropy, and must not contain placeholder markers (`replace_with`, `changeme`, `placeholder`, `secret`, `password`, `example`).
- `NOTIFICATION_EMAIL_PROVIDER` must not be `local_dev`. If `NOTIFICATION_EMAIL_ENABLED=true` and `smtp` is selected, `NOTIFICATION_SMTP_HOST` is required, `NOTIFICATION_SMTP_USE_TLS=true` is enforced, and `NOTIFICATION_SMTP_FROM_ADDRESS` must not end in `.local`.
- When `ATTACHMENT_STORAGE_PROVIDER=s3`, `ATTACHMENT_S3_BUCKET` is required along with either static S3 credentials or `ATTACHMENT_S3_USE_IAM_ROLE=true`.

## Environment Variable Reference

| Variable | Default | Production Requirement | Description |
|---|---|---|---|
| `APP_ENV` | `development` | `production` or `staging` | Runtime environment mode |
| `DATABASE_URL` | `None` | Required PostgreSQL URL | Primary database connection string (never logged) |
| `DB_POOL_SIZE` | `5` | Tuned per worker count (`1..50`) | SQLAlchemy QueuePool base size |
| `DB_MAX_OVERFLOW` | `10` | `0..50` | Maximum overflow connections |
| `DB_POOL_TIMEOUT_SECONDS` | `10` | `1..60` | Pool checkout timeout |
| `DB_POOL_RECYCLE_SECONDS` | `1800` | `60..86400` | Connection recycle interval |
| `CORS_ORIGINS` | `http://localhost:5173` | Explicit `https://` origins | Comma-separated or JSON array |
| `SESSION_COOKIE_SECURE` | `true` | Must be `true` | Requires HTTPS for session cookie |
| `SESSION_COOKIE_SAMESITE` | `lax` | `lax` or `strict` (`none` requires Secure) | Cookie SameSite policy |
| `AUTH_CSRF_SECRET` | `None` (ephemeral in dev) | Required >=32 random chars | HMAC key for session-bound CSRF |
| `TRUST_PROXY_HEADERS` | `false` | `true` only behind trusted reverse proxy | Controls `X-Forwarded-For` & `X-Forwarded-Proto` trust |
| `MAX_REQUEST_BODY_BYTES` | `16777216` | Must be `>= ATTACHMENT_MAX_SIZE_BYTES` | Rejects oversized `Content-Length` with `413` |
| `HSTS_MAX_AGE_SECONDS` | `31536000` | Applied only on HTTPS in staging/prod | `Strict-Transport-Security` max-age |
| `RATE_LIMIT_ENABLED` | `true` | `true` | PostgreSQL-backed API abuse protection |
| `ATTACHMENT_STORAGE_PROVIDER` | `local` | `local` or `s3` | Attachment storage backend |
| `SLA_WORKER_BATCH_SIZE` | `100` | `1..500` | SLA batch size |
| `SLA_WORKER_POLL_INTERVAL_SECONDS` | `30` | `1..300` | SLA worker sleep interval |
| `WORKER_SHUTDOWN_GRACE_SECONDS` | `15` | `1..120` | Graceful shutdown wait for in-flight cycle |
| `WORKER_HEARTBEAT_STALE_SECONDS` | `120` | `15..3600` | Threshold before worker heartbeat is flagged stale |
| `OPERATIONAL_RECORD_RETENTION_DAYS` | `30` | `>= 1` | Retention window for expired sessions/throttle buckets |
