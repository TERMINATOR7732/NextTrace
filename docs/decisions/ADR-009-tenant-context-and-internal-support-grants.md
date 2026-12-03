# ADR-009: Explicit Tenant Context, Internal Support Grants, and Transaction-Local RLS

- **Status:** Approved (Live PostgreSQL RLS Verification Pending DB Availability)
- **Date:** 2026-12-03
- **Milestone:** M01.4

## 1. Context

Internal Product Support Engineers (PSEs) must investigate customer issues across organizations, yet granting every internal role unrestricted access to all customer tenants violates least privilege. Simultaneously, pooled PostgreSQL connections must never leak tenant context across concurrent requests.

## 2. Decision

**Approved decision:**
1. Represent internal engineer access to a customer organization via an explicit, time-bounded, revocable, audited `OrganizationSupportGrant` (`organization_support_grants`) approved by a `Platform Admin` or `Support Manager` (self-grants forbidden).
2. Unify customer membership access and internal support grant access behind an immutable `TenantContext` (`app/tenancy/`) required explicitly by `TenantScopedRepository` methods.
3. Enforce defense-in-depth PostgreSQL `FORCE ROW LEVEL SECURITY` on tenant-scoped tables using transaction-local `set_config('app.current_organization_id', ..., true)` (`SET LOCAL` semantics).

## 3. Alternatives Considered

1. **Permanent `OrganizationMembership` Rows for Every PSE:** Rejected because it conflates internal staff identities with external customer organization members and leaves standing access active indefinitely.
2. **Connection-Level `SET app.current_organization_id`:** Rejected because pooled SQLAlchemy connections would retain tenant state across requests if cleanup failed.

## 4. Consequences

- **Positive:** Least-privilege, auditable, time-bounded internal support access; compile-time/runtime explicit `TenantContext` on repository calls; transaction-scoped RLS safe for connection pooling.
- **Negative:** Future ticket/investigation workflows (M02+) must issue or reference an active `OrganizationSupportGrant` (or ticket-assignment-backed grant) before an internal PSE accesses tenant rows.

## 5. Unresolved Considerations (Requires Verification)

- **Live PostgreSQL Non-Owner Role Testing:** Execute `test_postgres_rls_enforces_tenant_isolation_for_non_owner_role` against a real PostgreSQL 16+ database using a non-superuser, non-`BYPASSRLS` application role.
