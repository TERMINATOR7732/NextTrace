# ADR-002: Shared PostgreSQL Multi-Tenancy

- **Status:** Approved (with RLS evaluation pending M01)
- **Date:** 2026-12-03
- **Milestone:** M00

## 1. Context

NextTrace is operated by one support company and accessed by multiple external customer organizations. Customer data must remain strictly isolated while allowing internal PSEs and support managers to operate across authorized queues with auditable controls.

## 2. Decision

**Approved decision:** Use a **shared PostgreSQL database and shared schema** with mandatory `organization_id` ownership columns on every tenant-owned table, enforced via server-derived identity context and backend resource authorization.

## 3. Alternatives Considered

1. **Database-per-Tenant:** Rejected due to operational cost, connection pool fragmentation, and migration fan-out across dozens or hundreds of customer organizations on constrained/free-tier hosting.
2. **Schema-per-Tenant:** Rejected because Alembic migrations, ORM metadata management, and cross-organization PSE queries become fragile and hard to verify consistently.

## 4. Consequences

- **Positive:** Standard Alembic migrations, efficient connection pooling, predictable cost, and straightforward cross-tenant internal PSE operations under explicit RBAC.
- **Negative:** A missing tenant predicate in a backend query could expose cross-tenant data unless reinforced by defense-in-depth mechanisms and strict automated tests.

## 5. Unresolved Considerations (Requires Evaluation in M01)

- **PostgreSQL Row-Level Security (RLS) [Recommendation — Requires Evaluation]:** Strongly recommended as a defense-in-depth layer (`SET LOCAL app.current_organization_id`) in M01, balanced against internal PSE cross-tenant query ergonomics and connection-pool reset hygiene.
- **Composite Foreign Keys:** Evaluate enforcing `(organization_id, id)` composite foreign keys on child entities in M01/M02 to guarantee database-level cross-tenant link prevention.
