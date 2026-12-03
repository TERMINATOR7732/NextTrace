# ADR-005: Portable Split Deployment Strategy

- **Status:** Approved (Provider Selection Pending Evaluation)
- **Date:** 2026-12-03
- **Milestone:** M00

## 1. Context

NextTrace needs a deployment strategy that supports a static React frontend, a long-running/stateful-capable FastAPI API, managed PostgreSQL, and private object storage, while preserving strict cost discipline (₹0 during initial milestones) and avoiding premature cloud vendor lock-in.

## 2. Decision

**Approved decision:** Deploy the frontend (`apps/web`) to **Vercel** and host the FastAPI backend (`apps/api`), **PostgreSQL** database, and **private object storage** independently using standard protocols (ASGI/HTTP, PostgreSQL wire protocol, S3-compatible API).

## 3. Alternatives Considered

1. **Vercel Serverless Functions for Python Backend:** Rejected for core API hosting because connection pooling, long-running investigation requests, and Python dependency size constraints fit poorly with ephemeral lambda limits.
2. **All-in-One PaaS / Kubernetes Cluster:** Rejected in M00 due to unnecessary operational complexity and recurring cost before production traffic exists.

## 4. Consequences

- **Positive:** Frontend benefits from zero-config Vercel preview deployments and CDN caching; backend remains portable across any container host, VM, or PaaS; database and storage remain swappable via environment variables.
- **Negative:** Cross-origin cookie and CORS configuration must be carefully aligned between the Vercel frontend domain and the separate FastAPI API domain when authentication is added in M01.

## 5. Unresolved Considerations (Requires Evidence-Based Evaluation)

- **Backend & PostgreSQL Provider Selection [Recommendation — Requires Evaluation]:** No backend or PostgreSQL hosting provider is finalized in M00. Candidates must be benchmarked on free-tier reliability, sleep/cold-start impact, connection limits, TLS support, and cookie/domain routing before M01 staging deployment.
- **Cookie Domain Strategy for Auth (M01):** Evaluate custom subdomain routing (e.g., `app.<domain>` and `api.<domain>`) so `SameSite=Lax` first-party cookies work reliably without third-party cookie blocking.
