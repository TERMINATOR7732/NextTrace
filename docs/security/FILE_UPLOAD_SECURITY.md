# File Upload Security Policy (M11)

## Defense-in-Depth Controls

1. **Extension & MIME Type Allowlist (`apps/api/app/security/uploads.py`)**
   - Only explicitly allowlisted extensions and matching canonical MIME types are accepted:
     - `.txt`, `.log` -> `text/plain`
     - `.csv` -> `text/csv`
     - `.json` -> `application/json`
     - `.png` -> `image/png`
     - `.jpg`, `.jpeg` -> `image/jpeg`
     - `.pdf` -> `application/pdf`
   - Active/executable/scriptable formats (`.html`, `.svg`, `.js`, `.exe`, `.sh`, `.bat`, `.ps1`, `.zip`, etc.) are rejected with HTTP `422`.
2. **Magic-Byte & Content Signature Verification**
   - `png` must start with `\x89PNG\r\n\x1a\n`.
   - `jpg`/`jpeg` must start with `\xff\xd8\xff`.
   - `pdf` must start with `%PDF-`.
   - `txt`/`log`/`csv` must decode cleanly as UTF-8 without NUL (`\x00`) bytes.
   - `json` must decode as UTF-8 and parse as valid JSON (`json.loads`).
   - Header/signature mismatches (e.g., an executable renamed to `.png`) are rejected with HTTP `422` and recorded as `rejected` in `attachment_audit_events`.
3. **Streaming Size & Quota Enforcement**
   - Uploads are streamed in bounded chunks, rejecting empty (`0`-byte) payloads with `422` and payloads exceeding `attachment_max_size_bytes` (default `10 MiB`) mid-stream with HTTP `413` before full buffering.
   - Per-ticket (`attachment_max_count_per_ticket`, default `10`) and per-evidence (`attachment_max_count_per_evidence`, default `10`) active attachment limits are enforced with HTTP `409`.
4. **Filename Sanitization & Path Containment**
   - Directory components (`../`, `\`), control characters, quotes, and leading dots are stripped; filenames are normalized and bounded in length for `display_filename` only.
5. **Safe Download Headers**
   - Downloads always stream through authenticated API endpoints with:
     - `Content-Disposition: attachment; filename="<sanitized>"`
     - `X-Content-Type-Options: nosniff`
     - `Cache-Control: no-store`
     - `Content-Security-Policy: default-src 'none'; sandbox`
6. **Fail-Closed AV / Quarantine Gate**
   - When `attachment_require_av_scan = True` and no live AV scanner verdict is available, newly uploaded attachments are persisted as `scan_status = quarantined` and `availability_status = quarantined`.
   - Quarantined attachments are blocked from download (returning `404` to prevent probing/retrieval of unscanned binaries).
7. **Authorization, CSRF & Tenant Isolation**
   - Every upload and delete requires an authenticated session and valid `X-CSRF-Token`.
   - Customer endpoints require org membership and `customer.tickets.create` / `customer.tickets.read` (or `support.tickets.read`).
   - Internal endpoints require `support.tickets.read`, `support.internal_notes.read`, or `support.tickets.manage` plus an active `OrganizationSupportGrant` (or platform admin override).
   - Customer ticket endpoints only expose `visibility = customer_ticket` attachments; `internal_evidence` attachments, cross-tenant IDs, deleted attachments, and quarantined attachments all return `404` on download/metadata access.
