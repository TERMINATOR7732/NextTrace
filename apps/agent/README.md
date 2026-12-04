# NextTrace Local Diagnostic Agent (`apps/agent`)

Standalone, zero-dependency Python 3.12+ local diagnostic agent for NextTrace (M06 Foundation).

## Security & Scope (M06)

- Outbound-only HTTPS communication (`TLS` verified by default; no inbound listening ports).
- One-time enrollment code exchanged for a per-device bearer token (`ntda_...`).
- Windows DPAPI credential protection (`CryptProtectData` / `CryptUnprotectData`) with restricted `0600` file fallback on POSIX systems.
- Allowlisted M06 capabilities only: `agent.health`, `agent.version`, `agent.platform_info`.
- **No diagnostic command execution, shell/PowerShell execution, Docker calls, file uploads, or auto-updater in M06.**

## CLI Commands

```powershell
python -m nexttrace_agent version
python -m nexttrace_agent status
python -m nexttrace_agent enroll --api-url https://api.nexttrace.example --code <ONE_TIME_CODE> --device-name WORKSTATION-01
python -m nexttrace_agent run
python -m nexttrace_agent revoke
```

## Windows Executable Packaging

See [nexttrace-agent.spec](./nexttrace-agent.spec) and [scripts/build_windows_exe.ps1](./scripts/build_windows_exe.ps1).
