# NextTrace Local Diagnostic Agent

Cross-platform Python 3.12+ diagnostic agent packaged for Windows (`x64`) with per-user Inno Setup installation, Windows DPAPI credential storage, owner-only NTFS ACLs, single-instance lock, and allowlisted read-only diagnostic execution.

See [docs/M17_WINDOWS_AGENT.md](../../docs/M17_WINDOWS_AGENT.md) for the complete architecture, installer packaging guide, security model, and CLI lifecycle.

## CLI Quick Reference

```powershell
nexttrace-agent version
nexttrace-agent configure --api-url https://<nexttrace-host>
nexttrace-agent enroll --api-url https://<nexttrace-host> --code NT-AG-...
nexttrace-agent start
nexttrace-agent status --check-connectivity
nexttrace-agent rotate-token
nexttrace-agent install-autostart
nexttrace-agent stop
nexttrace-agent revoke --purge-config
```

## Build Windows Executable & Installer

```powershell
# Standalone PyInstaller executable only:
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_windows_exe.ps1

# Standalone executable + Inno Setup 6 installer (unsigned without Authenticode cert):
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_windows_installer.ps1
```

## Testing

```powershell
pytest -q tests
```
