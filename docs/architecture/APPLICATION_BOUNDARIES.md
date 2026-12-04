# NextTrace Application Boundaries

## 1. Overview

NextTrace serves two distinct human user groups and one non-human agent runtime through strictly separated trust and application boundaries.

## 2. Surfaces and Actors

### 2.1 Customer-Facing Web Surface
- **Actors:** Authorized users belonging to external customer organizations.
- **Capabilities (M02 Implemented & Future):** Sign in via cookie-backed sessions (`/login`), view organization-scoped support tickets (`/portal`), submit new support tickets (`/portal/tickets/new`), and inspect customer-safe ticket details (`/portal/tickets/:ticketId`). Future milestones will add customer-visible updates and approved diagnostic findings.
- **Hard Restrictions:**
  - Cannot view internal PSE investigation notes, escalation internals, or workforce metrics.
  - Cannot view or infer the existence of any other customer organization.
  - Cannot trigger or configure internal PSE diagnostic agents directly.

### 2.2 Internal Product Support Engineering (PSE) Web Surface
- **Actors:** Internal employees of the NextTrace operating company (PSEs, team leads, support managers, platform administrators).
- **Capabilities (M03–M04 Implemented & Future):** Use the PSE Workbench (`/internal`) and cross-organization ticket queues (`/internal/tickets` with `my_queue`, `team_queue`, `unassigned`, `waiting_on_customer`, `recently_updated` views) strictly within active `OrganizationSupportGrant` scope, open internal ticket workspaces (`/internal/tickets/:ticketId`), assign active internal engineers, update priority and validated workflow status, add `internal_note` and `customer_reply` messages, and review append-only activity timelines. Future milestones will add diagnostic runs, escalations/incidents, and operational analytics.
- **Hard Restrictions:**
  - Every cross-organization action must be explicitly authorized via platform-level internal roles and recorded in an immutable audit log.
  - Internal notes must be structurally separated from customer-visible comments at both the schema and API serializer levels.

### 2.3 Backend API Boundary (`apps/api`)
- **Single Source of Truth:** All state transitions, tenant scoping (`app/tenancy/`), RBAC checks (`app/authorization/`), and input validation happen inside FastAPI services.
- **Explicit Response Schemas:** Customer-facing endpoints and internal-facing endpoints must use distinct Pydantic response models so internal fields cannot leak by accidental ORM serialization.
- **No Trust in Client Claims:** Browser-supplied headers, query parameters, or JSON body organization IDs must never bypass or override the authenticated server-side session, membership, or `OrganizationSupportGrant` context.

### 2.4 Diagnostic Agent Boundary (`agent/pse-agent`, Planned M03+)
- **Actors:** Registered Windows diagnostic agent running on an internal PSE workstation.
- **Trust Posture:** Treated as a constrained, separately authenticated execution worker—not a trusted database client.
- **Restrictions:**
  - Never receives direct PostgreSQL credentials.
  - Communicates exclusively over HTTPS with the NextTrace API using scoped agent credentials.
  - Executes only manifest-approved operations inside unprivileged isolated containers.

## 3. Trust Boundary Matrix

| Boundary Crossing | Caller | Receiver | Verification Required (M01+/M03+) |
|---|---|---|---|
| Browser -> API | Customer / PSE Browser | FastAPI (`apps/api`) | Server session cookie, CSRF token, RBAC, tenant check |
| API -> PostgreSQL | FastAPI | PostgreSQL | Scoped DB role, parameterized queries, tenant predicates + RLS |
| API -> Object Storage | FastAPI | Private Bucket | Backend authorization before issuing short-lived signed URLs |
| Agent -> API | Windows PSE Agent | FastAPI | Agent registration token, operation lease, schema validation |
| Agent -> Container | Windows PSE Agent | Local Container | No Docker socket, no privileged flag, memory/CPU/time caps |
