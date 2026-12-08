# Storage Operations & Dry-Run Reconciliation

## Implementation Status

- **Implemented and tested:** Local storage availability probe (`check_availability()`), POSIX directory permissions (`0o750`), symlink rejection, root containment checks, failed-DB compensation cleanup (`delete_object` on `SQLAlchemyError`), S3 fail-closed checks when incomplete, and read-only dry-run reconciliation (`app/storage/reconciliation.py`).
- **Implemented but not tested against a live external service:** Live S3-compatible bucket reconciliation and `check_availability()` against a real S3/MinIO endpoint.
- **Documented future operational recommendations:** Scheduled read-only reconciliation runs (`python -m app.storage.reconciliation --verify-checksums`) alerting operators on `missing_objects`, `orphaned_objects`, or `checksum_mismatches`, plus manual two-person review before any orphan cleanup.

## Dry-Run Reconciliation Command

```bash
cd apps/api
python -m app.storage.reconciliation --verify-checksums
```

The command outputs JSON and exits `0` when clean or `1` when discrepancies exist (and `2` if `DATABASE_URL` is unset or provider is not `local`):

- `missing_objects`: Active `file_attachments` rows (`deleted_at IS NULL`) whose object file is absent on disk.
- `orphaned_objects`: Files inside `objects/` not referenced by any active `file_attachments` row.
- `checksum_mismatches`: Stored files whose SHA-256 digest differs from `file_attachments.sha256_checksum`.
- `stale_temp_files`: Temporary upload files in `tmp/` older than 1 hour.

**Safety guarantee:** Dry-run reconciliation never deletes files or mutates database rows.
