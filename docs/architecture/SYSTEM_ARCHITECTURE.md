# NextTrace System Architecture

## 1. Purpose and Product Context

**NextTrace** is an enterprise Product Support Engineering (PSE) Operations Platform operated by a single support organization for multiple customer organizations. It connects customer-facing support intake, internal engineering investigation workflows, controlled diagnostic execution, evidence traceability, SLA/escalation governance, and operational intelligence.

## 2. Architectural Style: Modular Monolith

NextTrace uses a **modular monolith** backend (`apps/api`) paired with an independent browser SPA (`apps/web`) and a separately installed Windows diagnostic agent (`agent/pse-agent`).

```text
+--------------------------+        HTTPS / JSON        +-------------------------------+
|   Browser Client (SPA)   | -------------------------> |      NextTrace API            |
|   apps/web (React/Vite)  |                            |      apps/api (FastAPI)       |
+--------------------------+                            |                               |
                                                        |  +-------------------------+  |
+--------------------------+   HTTPS / Signed Contracts |  | Core (Config/Log/CORS)  |  |
| Windows Diagnostic Agent | -------------------------> |  | Future Domain Modules   |  |
| agent/pse-agent (Python) |   (Planned M03+)           |  |  - identity / tenants   |  |
+--------------------------+                            |  |  - tickets / sla        |  |
                                                        |  |  - diagnostics / audit  |  |
                                                        |  +------------+------------+  |
                                                        +---------------|---------------+
                                                                        |
                                                +-----------------------+-----------------------+
                                                |                                               |
                                                v                                               v
                                     +---------------------+                         +---------------------+
                                     |     PostgreSQL      |                         | Private Object      |
                                     |  (Shared DB, RLS &  |                         | Storage (M03+)      |
                                     |   Org Ownership)    |                         | (Diagnostic         |
                                     +---------------------+                         |  Evidence Blobs)    |
                                     +---------------------+                         +---------------------+
```

## 3. Component Boundaries

### 3.1 Frontend (`apps/web`)
- Built with React, TypeScript, Vite, Tailwind CSS, and Lucide icons.
- Responsible exclusively for presentation, client-side routing, and invoking documented backend APIs.
- Never holds database credentials, never enforces authoritative tenant isolation, and never executes diagnostic commands.

### 3.2 Backend (`apps/api`)
- Built with Python 3.12+, FastAPI, SQLAlchemy 2.x, Alembic, and Pydantic v2.
- Serves as the single authoritative policy enforcement point for authentication (M01+), RBAC (M01+), multi-tenant isolation, workflow transitions, and audit logging.
- Organized by responsibility (`core`, `database`, `security`, `schemas`, `services`, `api`) with future domain modules isolated under `app/modules/<module>/`.

### 3.3 PostgreSQL Database
- Single authoritative relational store for transactional workflow state, tenant records, and audit trails.
- Configured with bounded connection pooling (`pool_size`, `max_overflow`, `pool_pre_ping`) to remain compatible with managed free-tier and production PostgreSQL limits.
- Schema evolution is strictly controlled via Alembic migrations (`apps/api/migrations/`).

### 3.4 Private Object Storage (Planned M03+)
- Stores large immutable artifacts such as redacted diagnostic bundles, log extracts, and investigation attachments.
- Never publicly listable or anonymously readable; access will be brokered by backend authorization using short-lived pre-signed URLs or authenticated streaming.

### 3.5 Windows Diagnostic Agent (`agent/pse-agent`, Planned M03+)
- Standalone Python executable installed on internal PSE Windows workstations.
- Operates outside browser sandboxes to run pre-approved, bounded diagnostic workflows inside isolated containers and upload redacted evidence to NextTrace.

## 4. Planned Future Module Boundaries (Post-M00)

| Module | Milestone | Primary Responsibility |
|---|---|---|
| `identity` | M01 | Argon2id authentication, server-managed sessions, CSRF, login throttling |
| `tenants` | M01 | Customer organizations, memberships, role-based & resource-level authorization |
| `tickets` | M02 | Support ticket lifecycle, customer-visible comments vs. internal PSE notes |
| `diagnostics` | M03 | Approved diagnostic catalogs, job dispatch, agent attestation, evidence ingestion |
| `sla` & `incidents` | M04+ | SLA policy timers, escalations, problem records, operational analytics |
| `knowledge` & `workforce` | Future | Root-cause articles, PSE shift capacity, operational reporting |

## 5. M00 Scope Confirmation

In **M00**, only the structural foundation (`apps/web` shell, `apps/api` health/readiness endpoints, SQLAlchemy/Alembic baseline, CI, and documentation) is implemented. No domain tables, authentication, or diagnostic execution exist yet.
