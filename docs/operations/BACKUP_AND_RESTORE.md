# Backup, Restore & Data Retention Procedures

## Implementation Status

- **Implemented and tested:** Automated non-destructive retention helper (`app/services/retention.py`) for expired `user_sessions`, `auth_login_attempts`, and `api_rate_limit_buckets` with `dry_run=True` default, and reproducible backup/restore verification script (`scripts/verify_pg_backup_restore.py`).
- **Implemented but not tested against a live external service:** Live `pg_dump` / `pg_restore` execution in CI against an external backup target (the script wraps standard PostgreSQL client binaries and was not run against a cloud backup bucket).
- **Documented future operational recommendations:** Automated daily encrypted `pg_dump` + WAL archiving (`pgBackRest` or managed snapshots), paired with object-storage snapshots and quarterly restore drills.

## PostgreSQL Backup Procedure

```bash
pg_dump --format=custom --no-owner --file=nexttrace_$(date -u +%Y%m%dT%H%M%SZ).dump "$DATABASE_URL"
```

## Clean-Database Restore & Verification

1. Provision a clean target database with `nexttrace_owner` and `nexttrace_app` roles (matching `NOSUPERUSER NOBYPASSRLS` for `nexttrace_app`).
2. Run the verification script:
   ```bash
   python scripts/verify_pg_backup_restore.py \
     --source-url "$SOURCE_DATABASE_URL" \
     --target-url "$RESTORE_VERIFY_DATABASE_URL" \
     --dump-file nexttrace_backup.dump
   ```
3. Confirm `alembic current` matches the expected head (`20261208_0016`) and verify `pg_class.relrowsecurity` / `relforcerowsecurity` are enabled on all tenant-owned tables.

## Object Storage Coordination & Ordering

- **Backup ordering:** Snapshot/sync attachment storage (`ATTACHMENT_LOCAL_ROOT/objects` or S3 bucket) **before** or concurrently with `pg_dump`, so database metadata (`file_attachments`) does not reference objects written after the storage snapshot.
- **Restore ordering:** Restore attachment storage objects **first**, then restore PostgreSQL (`pg_restore`), then run dry-run storage reconciliation:
  ```bash
  cd apps/api
  python -m app.storage.reconciliation --verify-checksums
  ```

## Data Retention Policy

- **Automated cleanup (`purge_expired_operational_records`):** Strictly limited to expired `user_sessions` older than `OPERATIONAL_RECORD_RETENTION_DAYS`, expired `auth_login_attempts`, and expired `api_rate_limit_buckets`.
- **Never automatically deleted:** `tickets`, `ticket_messages`, `ticket_activity_events`, `investigation_evidence`, `incidents`, `problems`, `post_incident_reviews`, `file_attachments`, `attachment_audit_events`, and `auth_audit_events`.
- **Suggested backup cadence:** Daily full PostgreSQL backups retained for 30 days; weekly backups retained for 90 days; monthly archive snapshots retained per compliance policy.
