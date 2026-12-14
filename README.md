# NextTrace

**Enterprise Product Support Engineering Operations Platform**

NextTrace connects customer support, engineering investigation, controlled diagnostic execution, and operational intelligence through auditable, multi-tenant workflows.

> **Current Status:** **Milestone M17 (Windows Diagnostic Agent, Installer & Enrollment Experience)**
> M17 builds on M00–M16.1 with a reproducible PyInstaller Windows executable (`nexttrace-agent.exe`), Inno Setup 6 per-user installer (`NextTraceAgent-Setup-0.7.0.exe`), single-instance Win32 background runner, owner-only NTFS ACLs, DPAPI credential protection, device token rotation, pairing code listing/revocation, and a refined `/internal/agents` PSE portal (`docs/M17_WINDOWS_AGENT.md`).

---

## Architecture Overview

NextTrace is structured as a modular monolith backend paired with an independent web client and a standalone local diagnostic agent:

- `apps/web` — React + TypeScript + Vite + Tailwind CSS + Lucide icons application
- `apps/api` — Python 3.12 + FastAPI + SQLAlchemy 2.x + Alembic + Pydantic v2 modular monolith API
- `apps/agent` — Standalone zero-dependency Python 3.12+ local diagnostic agent (M06 enrollment, heartbeat, DPAPI credential storage, safe job protocol)
- `packages/contracts` — Reserved for shared API/diagnostic schemas (post-M00)
- `infrastructure/` — Disposable local dev PostgreSQL Compose config and future deployment notes
- `docs/` — Architecture, application boundaries, deployment portability, security model, database conventions, and ADRs

---

## Technology Stack

| Layer | Technology |
|---|---|
| **Frontend** | React 18, TypeScript (strict), Vite 6, Tailwind CSS 3, Lucide React, React Router |
| **Frontend Testing** | Vitest, React Testing Library, Playwright |
| **Backend** | Python 3.12+, FastAPI, Pydantic v2, pydantic-settings, Uvicorn |
| **Database & Migrations** | PostgreSQL 16+, SQLAlchemy 2.x, psycopg v3, Alembic |
| **Backend Tooling** | pytest, httpx, Ruff, mypy (strict) |
| **CI** | GitHub Actions |

---

## Prerequisites

- **Node.js** 20+ (tested on Node v24) and **npm**
- **Python** 3.12+ and `pip` / `venv`
- **PostgreSQL 16+** (local install, or **Docker Desktop / Docker Engine** for the optional disposable dev Compose database)

> **Note:** Docker is **not** required to run the frontend (`apps/web`) or backend unit tests.

---

## Environment Configuration

1. Copy the root environment template:

   ```bash
   cp .env.example .env
   ```

2. Update `.env` locally with your disposable local database credentials if running PostgreSQL. Never commit `.env` or any real credentials.

Key variables in `.env.example`:

- `APP_ENV` (`development` | `test` | `staging` | `production`)
- `APP_NAME` (`NextTrace`)
- `API_V1_PREFIX` (`/api/v1`)
- `DATABASE_URL` (`postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE`)
- `CORS_ORIGINS` (explicit comma-separated origins, e.g., `http://localhost:5173`)
- `LOG_LEVEL` (`INFO`)
- `VITE_API_BASE_URL` (`http://localhost:8000`)

---

## Local Development Setup

### 1. Frontend (`apps/web`)

```bash
cd apps/web
npm install
npm run dev
```

The application shell runs at `http://localhost:5173`.

### 2. PostgreSQL (Optional Disposable Local Container)

To start a local development-only PostgreSQL 16 container (bound to `127.0.0.1:5432`):

```bash
POSTGRES_USER=nexttrace POSTGRES_PASSWORD=change-me-local POSTGRES_DB=nexttrace_dev \
  docker compose -f infrastructure/docker/docker-compose.dev.yml up -d
```

To stop without removing data:

```bash
docker compose -f infrastructure/docker/docker-compose.dev.yml down
```

To reset and wipe disposable local database data completely:

```bash
docker compose -f infrastructure/docker/docker-compose.dev.yml down -v
```

### 3. Backend (`apps/api`)

```bash
cd apps/api
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install --no-deps -r requirements.lock
pip install --no-deps -e .
uvicorn app.main:app --reload --port 8000
```

Available backend endpoints:

- `GET /api/v1/health` — Process liveness check (`200 OK`)
- `GET /api/v1/ready` — Dependency readiness check (`200 OK` when PostgreSQL is reachable; `503 Service Unavailable` otherwise)
- `POST /api/v1/auth/login` — Authenticate with email/password and receive an `HttpOnly` session cookie
- `POST /api/v1/auth/logout` — Revoke current session and clear cookie (CSRF-protected)
- `GET /api/v1/auth/me` — Return current authenticated user profile
- `GET /api/v1/auth/csrf` — Obtain session-bound `X-CSRF-Token`

---

## Database Migrations (Alembic)

Run from `apps/api` with `DATABASE_URL` configured:

```bash
# View migration history
alembic history

# Upgrade to latest revision
alembic upgrade head

# Downgrade one revision (disposable dev/test databases ONLY)
alembic downgrade -1
```

M00 includes only a baseline revision (`20261203_0001_m00_baseline.py`) and defines no domain tables.

---

## Testing & Verification Commands

### Frontend (`apps/web`)

```bash
cd apps/web
npm run lint
npm run typecheck
npm run test
npm run build
npx playwright install chromium   # one-time browser install
npm run test:e2e
```

### Backend (`apps/api`)

```bash
cd apps/api
ruff check app tests migrations
mypy app
python -m pytest -v -m "not integration"
python -m compileall app
```

To include live PostgreSQL integration tests:

```bash
TEST_DATABASE_URL="postgresql+psycopg://USER:PASSWORD@localhost:5432/DATABASE" python -m pytest -v
```

---

## Troubleshooting

- **PowerShell `npm.ps1 cannot be loaded` on Windows:** Invoke `npm.cmd` / `npx.cmd` or configure an appropriate user PowerShell execution policy.
- **Windows `python` opens Microsoft Store alias:** Use the explicit Python 3.12 interpreter path or activate `apps/api/.venv` before running commands.
- **`GET /api/v1/ready` returns `503`:** Expected when `DATABASE_URL` is unset or PostgreSQL is stopped. Verify PostgreSQL is running and `DATABASE_URL` uses `postgresql+psycopg://`.
- **Playwright fails with missing browser executable:** Run `npx playwright install chromium` inside `apps/web`.

---

## Milestone Roadmap

- **M00 (Completed):** Foundation & Repository Architecture
- **M01.1 (Completed):** Identity, Organization, Membership & Role/Permission Data Foundation
- **M01.2 (Completed):** Authentication (Argon2id + opaque server sessions + CSRF + throttling + audit)
- **M01.3 (Completed):** RBAC Enforcement & Backend Authorization (`app/authorization/`)
- **M01.4 (Completed):** Multi-Tenant Isolation, Internal Support Grants & PostgreSQL RLS (`app/tenancy/`)
- **M02 (Completed):** Customer Support Portal & Ticket Creation (`/portal`, `/api/v1/organizations/{organization_id}/tickets`)
- **M03 (Completed):** Internal Ticket Management & PSE Workflow Foundation (`/internal/tickets`, `/api/v1/internal/tickets/*`)
- **M04 (Completed):** Product Support Engineer Workbench (`/internal`, workbench queue views, triage filters, workspace layout)
- **M05 (Completed):** Investigation Evidence & Audit Timeline (`investigation_evidence`, secret redaction, unified chronological timeline)
- **M06 (Completed):** Secure Local Diagnostic Agent Foundation (`apps/agent`, enrollment codes, heartbeats)
- **M07 (Completed):** Sandboxed Diagnostic Execution Engine & Allowlisted Tools
- **M08 (Completed):** SLA, Response Targets & Escalation Engine (`sla_policies`, `ticket_sla_instances`, `ticket_escalations`)
- **M09 (Completed):** Incident & Problem Management, Post-Incident Reviews & Shared Multi-Org Disclosure (`docs/incidents/`, `docs/problems/`, `docs/decisions/ADR-013-incident-tenancy-and-shared-disclosure.md`)
- **M10 (Completed):** Knowledge Base & Runbook Management (`docs/knowledge/`, `docs/runbooks/`, `docs/decisions/ADR-014-knowledge-versioning-and-runbook-safety.md`)
- **M11 (Completed):** Secure File Attachments & Evidence Storage (`docs/storage/`)
- **M12 (Completed):** Notification & Communication Engine (`docs/notifications/`)
- **M13 (Completed):** PostgreSQL Integration, RLS & Concurrency Verification (`docs/database/POSTGRESQL_INTEGRATION_TESTING.md`)
- **M14 (Completed):** Production Readiness, Operational Reliability & Deployment Preparation (`docs/operations/`)
- **M15 / M16 / M16.1 (Completed):** Enterprise UI/UX Overhaul, Dark Mode, Product Acceptance Audit & PostgreSQL Verification
- **M17 (Completed):** Windows Diagnostic Agent, Per-User Installer & Enrollment Experience (`docs/M17_WINDOWS_AGENT.md`, `apps/agent`)

---

## Operational Documentation

- [Windows Diagnostic Agent & Installer Guide](docs/M17_WINDOWS_AGENT.md)

- [Production Configuration Reference](docs/operations/PRODUCTION_CONFIGURATION.md)
- [Health, Readiness & Dependency Monitoring](docs/operations/HEALTH_AND_READINESS.md)
- [Background Worker Operations](docs/operations/WORKER_OPERATIONS.md)
- [Backup, Restore & Data Retention Procedures](docs/operations/BACKUP_AND_RESTORE.md)
- [Storage Operations & Dry-Run Reconciliation](docs/operations/STORAGE_RECONCILIATION.md)
- [Operational Incident Response Runbook](docs/operations/INCIDENT_RESPONSE.md)
