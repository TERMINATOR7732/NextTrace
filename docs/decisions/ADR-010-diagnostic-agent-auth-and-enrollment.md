# ADR-010: Diagnostic Agent Authentication, Enrollment, and Safe Protocol (M06)

- **Status:** Accepted
- **Date:** 2026-12-04
- **Milestone:** M06 — Secure Local Diagnostic Agent Foundation

## Context

NextTrace requires a local workstation diagnostic agent (`apps/agent`) operated by internal Product Support Engineers (PSEs) to support future isolated diagnostic workflows. In M06, we establish the security, enrollment, credential, and protocol foundation **before** any diagnostic command or container execution is introduced.

## Decision

1. **Outbound-Only HTTPS Transport:**
   - The local agent initiates all communication outbound over TLS-verified HTTPS (`TLS >= 1.2`, hostname verification enabled).
   - The agent opens zero inbound listening ports and rejects arbitrary HTTP redirects.

2. **One-Time Enrollment Codes & Per-Device Bearer Credentials:**
   - Authorized internal users (`support.diagnostics.execute` or `platform.users.manage`) generate short-lived, single-use pairing codes (`NT-AG-...`) via `POST /api/v1/internal/agents/enrollment-codes`.
   - Pairing codes are stored only as SHA-256 digests (`code_hash`) and are invalidated immediately on first exchange or expiration.
   - `POST /api/v1/agent/enroll` exchanges a valid pairing code for a per-device credential (`ntd_...`), stored server-side only as `credential_hash`.

3. **Strict Auth Plane Separation:**
   - Agent endpoints (`/api/v1/agent/heartbeat`, `/api/v1/agent/jobs/next`) require `Authorization: Bearer <device_token>` via `require_authenticated_agent` and explicitly reject browser session cookies.
   - User/internal endpoints reject agent bearer tokens.

4. **Local Credential Protection:**
   - On Windows, the agent protects its device token using Windows DPAPI (`CryptProtectData` / `CryptUnprotectData` with `CRYPTPROTECT_UI_FORBIDDEN`) under `%LOCALAPPDATA%\NextTrace\Agent`.
   - On POSIX systems, it uses owner-only `0600` file permissions.
   - Logs pass through `SecretRedactionFilter` so bearer tokens and enrollment codes are never written to disk or stdout.

5. **Safe Job Protocol Boundary (No Execution in M06):**
   - `GET /api/v1/agent/jobs/next` returns a versioned envelope (`protocol_version = "1.0"`) over tenant-scoped `diagnostic_agent_jobs` (protected by `FORCE ROW LEVEL SECURITY` in PostgreSQL).
   - Only M06 metadata capabilities (`agent.health`, `agent.version`, `agent.platform_info`) are allowlisted.
   - Any unknown capability, expired job, or payload containing shell/command fields is rejected; **no shell, PowerShell, or Docker execution exists in M06**.

## Consequences

- Device revocation (`POST /api/v1/internal/agents/{device_id}/revoke`) takes effect immediately on the next agent heartbeat or job poll (`401` / exit code `2`).
- Future milestones can layer isolated diagnostic runners on top of an already-audited enrollment, revocation, and tenant-scoped job protocol boundary.
