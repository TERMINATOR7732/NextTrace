# Attachment Upload Lifecycle & Cleanup (M11)

## Upload Lifecycle

1. **Pre-Validation & Quota Check**: Service verifies ticket/evidence scope in the authorized organization, checks active attachment count against configured limits, and validates filename extension + declared MIME type.
2. **Streamed Write & Hashing**: `AttachmentStorageProvider.store_stream()` writes chunks to a temporary object/file while computing SHA-256 checksum, verifying magic-byte/content signatures, and enforcing `attachment_max_size_bytes`.
3. **Commit vs. Compensation**:
   - On validation error (`422`) or size limit exceeded (`413`), any temporary/partial object is removed, a `rejected` `AttachmentAuditEvent` is committed, and the error is returned.
   - On storage provider failure, HTTP `503` is returned without writing a dangling `file_attachments` row.
   - On database persistence failure after storage write, the service compensates by deleting the newly written object key from storage.
4. **Availability & Scan State**:
   - Default local/dev mode (`attachment_require_av_scan = False`): `scan_status = not_scanned`, `availability_status = available`.
   - Strict AV mode (`attachment_require_av_scan = True`): `scan_status = quarantined`, `availability_status = quarantined`, `quarantined` audit event logged, download blocked until scanned `clean`.

## Soft-Delete & Cleanup

- Internal engineers with `support.tickets.manage` + `support.internal_notes.read` + active org grant can delete an attachment via `DELETE /api/v1/internal/tickets/{ticket_id}/attachments/{attachment_id}`.
- Deletion marks `deleted_at`, `deleted_by_user_id`, and `availability_status = deleted`, commits a `deleted` `AttachmentAuditEvent`, and best-effort deletes the backing object via `storage.delete_object(object_key)` (logging a warning if physical object cleanup fails so a future reconciliation sweep can reclaim orphaned objects).
- Once deleted, `file_attachments` rows remain for audit traceability while list and download endpoints exclude `deleted_at IS NOT NULL` records (returning `404` on direct access).
