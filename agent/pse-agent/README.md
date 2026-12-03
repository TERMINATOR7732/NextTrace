# NextTrace PSE Diagnostic Agent (Deferred — Beyond M00)

This directory is reserved for the standalone **Product Support Engineer (PSE) Diagnostic Agent**.

## Intended Role

The PSE Diagnostic Agent will run independently on Windows workstations used by internal Product Support Engineers, separate from the browser application. It will execute pre-approved, bounded diagnostic workflows inside isolated containers and return redacted, auditable evidence to the NextTrace backend.

## Planned Architecture (Not Implemented in M00)

- **Language:** Python 3.12+
- **Distribution:** Standalone Windows executable packaged via a Windows installer
- **Execution Isolation:** Ephemeral, unprivileged containers with no Docker socket mount, no arbitrary shell execution, strict CPU/memory/timeout limits, and restricted outbound networking
- **Security & Auditability:** Output redaction prior to upload and signed, auditable execution records

See [DIAGNOSTIC_SECURITY.md](../../docs/security/DIAGNOSTIC_SECURITY.md) and [ADR-004](../../docs/decisions/ADR-004-python-windows-diagnostic-agent.md) for architectural and security requirements.
