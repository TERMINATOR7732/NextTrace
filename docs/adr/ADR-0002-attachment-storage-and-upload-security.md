# ADR-0002: Attachment Storage Abstraction & Upload Security Policy

- **Status**: Accepted
- **Date**: 2026-12-07
- **Milestone**: M11 — Secure File Attachments & Evidence Storage

## Context

NextTrace requires file attachment support for both customer support tickets and internal investigation evidence. Direct unmediated filesystem uploads or presigned public bucket URLs risk path traversal, cross-tenant object enumeration, MIME-sniffing XSS, unbounded memory buffering, and silent security degradation if an object store is misconfigured.

## Decision

1. **Backend-Mediated Storage Abstraction**: Introduce `AttachmentStorageProvider` with `LocalFilesystemStorageProvider` (atomic temp-file writes, strict root containment) for local development/testing and `S3CompatibleStorageProvider` for staging/production.
2. **Fail-Closed Provider Selection**: Never fall back silently from `s3` to `local`. Staging and production settings enforce `attachment_storage_provider == "s3"` and `attachment_s3_bucket` at startup.
3. **Opaque Keys & Server-Side Streaming Validation**: Store objects strictly under `org/{organization_id}/attachments/{attachment_id}` with sanitized metadata in `file_attachments`. Validate allowlisted extension/MIME pairs, magic-byte/UTF-8/JSON signatures, SHA-256 digests, and streaming byte limits before committing metadata.
4. **Strict Visibility & Tenant Isolation**: Enforce organization-scoped RLS (`ENABLE` + `FORCE ROW LEVEL SECURITY`) on `file_attachments` and `attachment_audit_events`, separate `customer_ticket` from `internal_evidence` visibility, and return `404` for cross-tenant, deleted, or quarantined attachments.
5. **Safe Download Delivery**: Serve all downloads through authenticated endpoints with `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, `Cache-Control: no-store`, and `Content-Security-Policy: default-src 'none'; sandbox`.

## Consequences

- Zero unauthenticated or cross-tenant direct object URLs are exposed.
- Large uploads cannot exhaust API worker memory or bypass size caps via spoofed `Content-Length` headers.
- Enabling `attachment_require_av_scan = True` without a live AV worker safely quarantines uploads rather than serving unscanned binaries.
