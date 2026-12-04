# Diagnostic Agent Security Model

## 1. Overview

The NextTrace local diagnostic agent (`apps/agent`, foundation established in M06) runs on an internal PSE's workstation to support diagnostic workflows requested during support engineering investigations. Because diagnostics may inspect logs, system telemetry, or customer-supplied artifacts, the agent operates under a strict least-privilege containment model.

In **M06**, enrollment, protected local credential storage, heartbeats, and safe versioned job envelope validation (`protocol_version = "1.0"`) were established.

In **M07**, the sandboxed diagnostic execution engine is implemented with:
- Four predefined, read-only capabilities (`diagnostic.http_health_check`, `diagnostic.dns_lookup`, `diagnostic.tls_certificate_inspect`, `diagnostic.log_pattern_analysis`).
- Server-side + agent-side target authorization, private-IP blocking, and DNS-rebinding checks.
- A fail-closed Docker sandbox provider (`ReadonlyRootfs`, `CapDrop=["ALL"]`, `no-new-privileges`, `Memory`/`NanoCpus`/`PidsLimit`, non-root `65532:65532`, immutable `sha256:` digest allowlist, timeout kill + forced cleanup) that returns `SANDBOX_UNAVAILABLE` if Docker or the approved image is absent and never falls back to host execution.

## 2. Trust Boundary

- The diagnostic agent runs on an internal PSE's Windows workstation—**never** inside the NextTrace API host and **never** inside a customer's browser.
- The agent is treated as an untrusted execution environment relative to the core database: it holds **no** database credentials and only interacts with `apps/api` via authenticated, scoped HTTPS endpoints.

## 3. Mandatory Isolation Controls (M03+)

1. **No Docker Socket Mounting:** Containers launched by the agent must never mount `/var/run/docker.sock` or Windows named Docker pipes.
2. **No Privileged Containers:** `--privileged` and dangerous Linux capabilities (`CAP_SYS_ADMIN`, `CAP_NET_ADMIN`, host PID/network namespaces) are forbidden.
3. **No Arbitrary Shell Execution:** The agent must only invoke pre-registered, versioned diagnostic operation manifests with validated typed parameters—never raw user-supplied shell strings.
4. **Restricted Outbound Connectivity:** Diagnostic containers run with outbound networking disabled (`--network=none`) by default unless a specific approved operation explicitly requires an allowlisted target.
5. **Resource Limits:** Every diagnostic container must enforce hard CPU quotas, memory limits, PID limits, and read-only root filesystems where applicable.
6. **Execution Timeouts:** Bounded wall-clock timeouts terminate hung diagnostic containers automatically.
7. **Automatic Cleanup:** Containers, temporary scratch volumes, and intermediate files are forcefully removed immediately after output capture (including on failure/timeout).
8. **Output Redaction:** Standard output, standard error, and collected evidence bundles pass through deterministic secret/PII redaction rules before upload to NextTrace storage.
9. **Auditable Execution History:** Every diagnostic run records who requested it, which ticket/organization it belonged to, the exact manifest ID and version, input parameter hashes, exit status, and timestamps.
