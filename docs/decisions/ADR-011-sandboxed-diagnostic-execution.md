# ADR-011: Sandboxed Diagnostic Execution Engine & Allowlisted Tools (M07)

- **Status:** Accepted
- **Date:** 2026-12-04
- **Milestone:** M07 — Sandboxed Diagnostic Execution Engine & Allowlisted Tools

## Context

M06 established secure agent enrollment, DPAPI credential protection, and versioned job polling with zero execution. M07 introduces controlled, read-only diagnostic execution requested by authorized internal Product Support Engineers (PSEs) from the ticket workspace.

## Decision

1. **Strict Capability Registry (No Arbitrary Commands):**
   - Only 4 predefined capabilities are registered (`diagnostic.http_health_check`, `diagnostic.dns_lookup`, `diagnostic.tls_certificate_inspect`, `diagnostic.log_pattern_analysis`).
   - Both the backend (`app/services/diagnostic_registry.py`) and local agent (`nexttrace_agent/execution/validator.py`) validate capability IDs and typed parameters and reject command/shell/script/image/entrypoint keys.

2. **Server-Side Target Authorization & DNS-Rebinding Protection:**
   - Network diagnostics target a single validated hostname and permitted port (`443` or `8443`).
   - Private, loopback, link-local, multicast, and reserved IP ranges (and `.local`/`.internal`/metadata hostnames) are blocked unless explicitly authorized by an admin-managed `OrganizationDiagnosticTargetPolicy`.
   - Diagnostic tools re-validate resolved DNS IP addresses before connecting.

3. **Fail-Closed Docker Sandbox:**
   - `DockerSandboxProvider` runs containers from an allowlisted immutable `sha256:` digest (`APPROVED_DIAGNOSTIC_IMAGE_DIGEST`), with `ReadonlyRootfs=True`, `CapDrop=["ALL"]`, `SecurityOpt=["no-new-privileges:true"]`, `Privileged=False`, `Binds=[]`, `User="65532:65532"`, `Memory`, `NanoCpus`, `PidsLimit`, `NetworkMode="none"` (for offline tools), and strict timeout kill + forced removal.
   - If Docker or the approved local image digest is unavailable, the agent fails closed (`SANDBOX_UNAVAILABLE` / `SANDBOX_IMAGE_MISSING`) and **never** falls back to host execution.

4. **Atomic Claim, Replay Protection & Evidence Integration:**
   - Jobs are claimed atomically (`queued` -> `claimed`) with short expiry and non-replayable terminal states.
   - Only `succeeded` jobs create internal-only `InvestigationEvidence` (`visibility="internal_only"`), with deterministic secret redaction. Failed/timed-out/unavailable runs record safe `TicketActivityEvent` entries without fabricating evidence.
