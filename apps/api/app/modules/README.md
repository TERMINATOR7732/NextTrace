# Domain Modules (Deferred — Beyond M00)

NextTrace is architected as a **modular monolith**. Future domain modules will live under `apps/api/app/modules/<module_name>/` with explicit service interfaces and strict tenant ownership boundaries.

## Planned Modules (Not Implemented in M00)

- `identity` (M01): Custom authentication, Argon2id credentials, server-managed sessions
- `tenants` (M01): Customer organizations, memberships, RBAC, isolation guards
- `tickets` (M02+): Support tickets, customer portal workflows, internal engineering notes
- `diagnostics` (M03+): Diagnostic job orchestration, evidence storage, agent contracts
- `sla` / `incidents` / `knowledge` / `workforce` (Future milestones)

See [SYSTEM_ARCHITECTURE.md](../../../../docs/architecture/SYSTEM_ARCHITECTURE.md) and [ADR-001](../../../../docs/decisions/ADR-001-modular-monolith.md).
