# Attachment Storage Architecture (M11)

## Overview

NextTrace M11 introduces secure file attachments for customer support tickets (`visibility = customer_ticket`) and internal investigation evidence (`visibility = internal_evidence`) behind a strict backend-mediated storage abstraction. Clients never receive raw filesystem paths, S3 credentials, or internal object keys.

## Storage Provider Abstraction

All binary persistence goes through `AttachmentStorageProvider` (`apps/api/app/storage/base.py`) resolved by `get_storage_provider(settings)` (`apps/api/app/storage/factory.py`):

- **`local` (`LocalFilesystemStorageProvider`, `apps/api/app/storage/local.py`)**
  - Intended for local development and automated testing (`app_env` in `development`, `test`, `local`).
  - Rejects relative root paths in non-dev/test environments unless explicitly allowed; resolves every object key via strict containment checks (`_resolve_safe_path`) to prevent path traversal (`..`, symlinks, null bytes, backslashes).
  - Writes via temporary files + `os.fsync` + atomic `os.replace`, enforcing `max_bytes` while streaming and cleaning up temp files on any failure.
- **`s3` (`S3CompatibleStorageProvider`, `apps/api/app/storage/s3.py`)**
  - Fail-closed S3-compatible object storage contract (AWS S3 / MinIO / Cloudflare R2 / compatible endpoint) using `boto3` when installed and configured (`attachment_s3_bucket`).
  - **No silent fallback**: If `attachment_storage_provider == "s3"` and configuration, credentials, or `boto3` are missing or the bucket is unreachable, `get_storage_provider` / provider methods raise `StorageConfigurationError` or `StorageUnavailableError` (mapped to HTTP `503`), never falling back to local disk.
  - Staging and production configurations (`apps/api/app/core/config.py`) require `attachment_storage_provider == "s3"` and a non-empty `attachment_s3_bucket`.

## Opaque Object Key Layout

Object keys are server-generated opaque UUID paths via `generate_opaque_object_key`:

```text
org/{organization_id}/attachments/{attachment_id}
```

User-supplied filenames are stored strictly as sanitized display metadata (`display_filename` in `file_attachments`) and are never used in filesystem paths or object keys.

## Database & Tenancy Model

- **`file_attachments`** (`apps/api/app/models/attachment.py`): Tenant-owned (`organization_id`), linked to `ticket_id` and optionally `evidence_id`, tracking `visibility`, `display_filename`, `object_key`, `content_type`, `size_bytes`, `sha256_checksum`, `uploaded_by_user_id`, `storage_provider`, `scan_status`, `availability_status`, and soft-deletion fields (`deleted_at`, `deleted_by_user_id`).
- **`attachment_audit_events`**: Immutable tenant-owned audit log (`uploaded`, `downloaded`, `deleted`, `rejected`, `quarantined`) storing metadata (`display_filename`, `size_bytes`, `sha256_checksum`, rejection reason) without ever storing file bytes.
- Both tables have PostgreSQL `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` in migration `20261207_0014_m11_attachments.py`.
