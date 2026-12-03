# NextTrace Deployment Architecture

## 1. Target Topology

NextTrace separates frontend delivery, API compute, relational persistence, object storage, and workstation diagnostics so each tier can scale and be hosted independently without vendor lock-in.

| Component | Target Hosting Direction | Status in M00 |
|---|---|---|
| Frontend (`apps/web`) | Vercel (static Vite build + SPA routing) | Local build verified; not deployed |
| Backend (`apps/api`) | Independently hosted Python/FastAPI container or ASGI service | Local service verified; provider TBD |
| Database | Managed PostgreSQL 16+ | Local/disposable setup documented; no cloud DB provisioned |
| Object Storage | Private S3-compatible bucket (for diagnostic evidence) | Deferred beyond M00 |
| Diagnostic Agent (`agent/pse-agent`) | Standalone Windows executable + installer on PSE workstations | Deferred beyond M00 |

## 2. Portability Principles

1. **Zero Provider-Specific Runtime SDKs in Core Code:** `apps/api` relies solely on standard ASGI (`uvicorn`), SQLAlchemy 2.x, and `psycopg` (PostgreSQL wire protocol). Moving between hosting providers requires only updating environment variables.
2. **Environment-Driven Configuration:** All runtime behavior (`DATABASE_URL`, `CORS_ORIGINS`, `APP_ENV`, `LOG_LEVEL`) is injected via environment variables validated at startup by Pydantic Settings.
3. **Bounded Connection Pooling:** Default SQLAlchemy pool settings (`pool_size=5`, `max_overflow=10`, `pool_pre_ping=True`) avoid exhausting connection limits on constrained free-tier or serverless PostgreSQL offerings.
4. **Explicit Health vs. Readiness Probes:**
   - `GET /api/v1/health` supports process liveness checks without touching the database.
   - `GET /api/v1/ready` verifies live PostgreSQL connectivity (`SELECT 1`) for load balancer traffic gating.

## 3. Free-Tier & Provider Evaluation Requirements (Pre-Deployment)

Before selecting a production/staging backend and database provider in a future milestone, evaluate candidates against:
- **Zero-cost / ₹0 constraint compliance** during early development (no credit-card-gated surprise overages).
- **Cold-start and idle behavior** (avoiding broken long-running investigation requests or dropped DB connections).
- **PostgreSQL compatibility** (support for PostgreSQL 16+, Row-Level Security, and standard `psycopg` connections).
- **Connection limits** (ensuring Alembic migrations and FastAPI worker pools fit comfortably under max connection caps).
- **TLS enforcement** (`sslmode=require` support for hosted PostgreSQL and HTTPS termination for the API).

No final backend or database hosting provider is selected or provisioned in M00.
