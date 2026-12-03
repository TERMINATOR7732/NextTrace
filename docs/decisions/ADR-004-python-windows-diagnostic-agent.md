# ADR-004: Python Windows Diagnostic Agent Architecture

- **Status:** Approved (Implementation Deferred to M03+)
- **Date:** 2026-12-03
- **Milestone:** M00

## 1. Context

Product Support Engineers (PSEs) need to execute repeatable technical diagnostics (log parsing, network checks, artifact inspection, reproduction probes) safely. Browsers cannot execute isolated local container diagnostics or manage workstation-level tooling securely.

## 2. Decision

**Approved decision:** Build a **standalone Python diagnostic agent** (`agent/pse-agent`) packaged as a Windows executable and distributed via a Windows installer, operating independently of the browser and executing only pre-approved diagnostic operations inside isolated containers.

## 3. Alternatives Considered

1. **Running Diagnostics Inside the Hosted FastAPI Backend:** Rejected because arbitrary diagnostic workloads consume unpredictable CPU/memory, expose the multi-tenant API server to untrusted customer artifacts, and cannot access PSE workstation-local contexts.
2. **Browser Extension / Native Messaging Bridge:** Rejected due to browser vendor fragmentation, restricted OS diagnostics capabilities, and fragile enterprise distribution.

## 4. Consequences

- **Positive:** Keeps multi-tenant backend compute predictable and isolated; provides PSEs a consistent Windows desktop workflow; enforces container resource/network boundaries on diagnostic runs.
- **Negative:** Requires Windows packaging, code-signing considerations, version compatibility management (`packages/contracts`), and strict API attestation between agent and backend.

## 5. Unresolved Considerations (Requires Evaluation in M03)

- **Windows Packaging & Installer Tooling [Recommendation — Requires Evaluation]:** Evaluate PyInstaller/Nuitka + Inno Setup/WiX Toolset for reproducible Windows builds and safe auto-update verification.
- **Container Runtime Prerequisites on PSE Workstations:** Evaluate Docker Desktop vs. Podman / WSL2 backend requirements for enterprise Windows environments.
