# NextTrace M17 — Windows Diagnostic Agent Distribution, Installer & Enrollment

## Overview

NextTrace M17 delivers a distributable Windows (`x64`) local diagnostic agent executable (`nexttrace-agent.exe`), an Inno Setup 6 per-user installer (`NextTraceAgent-Setup-0.7.0.exe`), single-instance background execution, DPAPI-protected credential storage, pairing code audit/revocation, credential rotation, and a refined Product Support Engineer (PSE) enrollment workspace at `/internal/agents`.

> [!NOTE]
> **Security Scope & Signing Notice:** The agent remains a **read-only**, allowlisted diagnostic tool (`apps/agent`) using outbound HTTPS + hashed Bearer credentials. No remote shell, arbitrary PowerShell, or arbitrary command execution exists. Community/local builds produced without an enterprise Authenticode signing certificate are **unsigned** and are always labeled honestly as such (`NotSigned` / `Unsigned build`) alongside verified SHA-256 checksums.

---

## Architecture & Trust Boundary

1. **Execution Model — Non-Admin User-Level Background Runner:**
   - Credentials are protected with **Windows DPAPI** (`CryptProtectData` / `CryptUnprotectData` without `CRYPTPROTECT_LOCAL_MACHINE`), binding `device_token.bin` to the logged-in PSE Windows user account.
   - Running as an interactive user background process (`nexttrace-agent.exe start` -> detached hidden `run` process, optional `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`) avoids requiring local administrator UAC elevation and preserves native DPAPI user-context binding.
2. **Permissive Least-Privilege & File ACLs:**
   - Application files install to `%LOCALAPPDATA%\NextTrace\AgentApp` (`PrivilegesRequired=lowest`).
   - State, configuration, credentials, and logs live in `%LOCALAPPDATA%\NextTrace\Agent` with inheritance disabled and owner-only NTFS ACLs (`icacls /inheritance:r /grant:r *<USER_SID>:F` on files, `:(OI)(CI)F` on directories).
3. **Single-Instance & Graceful Windows Shutdown:**
   - Mutual exclusion is enforced via a session-local Win32 Named Mutex (`Local\NextTraceAgentMutex_<hash>`) scoped to the resolved state directory.
   - Graceful stop uses a Win32 Named Event (`Local\NextTraceAgentStop_<hash>`) plus `SetConsoleCtrlHandler` handling `CTRL_C_EVENT`, `CTRL_BREAK_EVENT`, `CTRL_CLOSE_EVENT`, `CTRL_LOGOFF_EVENT`, and `CTRL_SHUTDOWN_EVENT`.
   - Reconnect loops use bounded exponential backoff with jitter (`compute_reconnect_delay_seconds`), avoiding busy loops during API outages.
4. **Configuration & Credential Hygiene:**
   - `config.json` strictly rejects secret/token keys (`device_token`, `enrollment_code`, `token`, `secret`, `password`, `authorization`, `bearer`).
   - Silent overwrites during `enroll` raise `AlreadyEnrolledError` unless `--force` is passed explicitly; changing server origin requires `--allow-url-change`.
   - Plaintext HTTP is rejected unless both `--allow-insecure-localhost-http` AND a loopback host (`127.0.0.1` / `localhost`) are specified for local development.
   - Rotating log files (`nexttrace-agent.log`, 1 MiB × 3 backups) redact Bearer tokens, `ntd_*` / `ntda_*` tokens, and `NT-AG-*` / `ntec_*` pairing codes.

---

## Backend APIs & Database Extensions (M17)

- **Alembic migration `20261214_0019`:** adds `revoked_at` / `revoked_by_user_id` to `agent_enrollment_codes` and `credential_rotated_at` to `diagnostic_agent_devices`.
- **Rate Limiting & Audit:** IP-based fixed-window rate limits on `POST /api/v1/agent/enroll` and `POST /api/v1/internal/agents/enrollment-codes`; failed enrollment attempts record `agent_enrollment_failed` events in `auth_audit_events`.
- **New Endpoints:**
  - `GET /api/v1/internal/agents/enrollment-codes`: List pending/used/expired/revoked pairing codes (never returns hashes or raw codes).
  - `POST /api/v1/internal/agents/enrollment-codes/{code_id}/revoke`: Revoke a pending pairing code prior to use (`409` if already used).
  - `POST /api/v1/agent/rotate-credential`: Authenticated device rotates its Bearer token and immediately invalidates the prior credential (`agent_credential_rotated` audit event).
  - `GET /api/v1/internal/agents/installer/metadata` & `/download`: Optional server-hosted `.exe` installer metadata (with SHA-256 verification against `AGENT_INSTALLER_SHA256`) and download (`404` when unconfigured or checksum fails).

---

## Building the Windows Executable & Installer

Prerequisites on Windows 10/11 x64:
- Python 3.12 with PyInstaller (`apps/agent/.venv-build\Scripts\pyinstaller.exe`)
- Free OSS **Inno Setup 6** (`ISCC.exe`, e.g., `winget install --id JRSoftware.InnoSetup --scope user`)

Build reproducible artifacts (`apps/agent/dist/` — gitignored):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File apps\agent\scripts\build_windows_installer.ps1
```

Outputs:
- `apps\agent\dist\nexttrace-agent.exe` + `.sha256`
- `apps\agent\dist\NextTraceAgent-Setup-0.7.0.exe` + `.sha256`

To host the verified installer directly from the NextTrace API (optional):

```bash
AGENT_INSTALLER_PATH=/path/to/NextTraceAgent-Setup-0.7.0.exe
AGENT_INSTALLER_SHA256=<64-hex-sha256-digest>
```

---

## CLI Workflow & Troubleshooting

```powershell
# 1. Inspect local status & capabilities
nexttrace-agent.exe version
nexttrace-agent.exe status --check-connectivity

# 2. Enroll workstation with one-time code from /internal/agents
nexttrace-agent.exe enroll --api-url https://support.company.example --code NT-AG-...

# 3. Run in background (or install per-user logon autostart)
nexttrace-agent.exe start
nexttrace-agent.exe install-autostart

# 4. Rotate Bearer token cleanly without re-enrolling
nexttrace-agent.exe rotate-token

# 5. Stop runner / revoke local credentials
nexttrace-agent.exe stop
nexttrace-agent.exe revoke --purge-config
```

- **Agent stopped with exit code `2`:** Server revoked the device (`Revoked` on `/internal/agents`). Issue a fresh pairing code and re-enroll (`--force`).
- **Logs location:** `%LOCALAPPDATA%\NextTrace\Agent\logs\nexttrace-agent.log` (secrets redacted).
- **Uninstall policy:** Uninstalling stops any running agent, removes user PATH / HKCU Run entries, and prompts interactively (or honors `/PURGESTATE=1` silently) before removing `%LOCALAPPDATA%\NextTrace\Agent`.

---

## Verification

Automated script verifying silent install, invalid code rejection, live enrollment, DPAPI & NTFS ACL checks, duplicate-instance blocking, live connectivity check, token rotation, and clean uninstall:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File apps\agent\scripts\verify_windows_installer.ps1
```
