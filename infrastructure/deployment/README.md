# Deployment Configuration (Deferred — Beyond M00)

Production deployment manifests and provider-specific configuration are intentionally deferred beyond M00.

## Target Architecture Summary

- **Frontend (`apps/web`):** Vercel (static/SPA deployment)
- **Backend (`apps/api`):** Independently hosted FastAPI service (provider selection pending free-tier and operational evaluation)
- **Database:** Managed PostgreSQL
- **Object Storage:** Private S3-compatible object storage (beyond M00)

See [DEPLOYMENT_ARCHITECTURE.md](../../docs/architecture/DEPLOYMENT_ARCHITECTURE.md) and [ADR-005](../../docs/decisions/ADR-005-deployment-strategy.md) for portability and evaluation criteria.
