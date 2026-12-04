# Multi-Tenant Isolation Architecture

## 1. Implementation Status (M01.4)

| Control Layer | Status | Notes |
|---|---|---|
| Tenant-aware data modeling (`organization_id`, FKs) | **Implemented & Tested (M01.1)** | Explicit ownership columns and `ON DELETE RESTRICT` |
| `TenantContext` & `require_tenant_context` | **Implemented & Tested (M01.4)** | Separates customer membership vs. internal support grants |
| Explicit internal PSE grants (`organization_support_grants`) | **Implemented & Tested (M01.4)** | Time-bounded, revocable, audited; no self-granting |
| Tenant-aware repositories (`TenantScopedRepository`) | **Implemented & Tested (M01.4)** | Requires explicit `TenantContext` on tenant queries |
| Request-local `ContextVar` isolation | **Implemented & Tested (M01.4)** | Verified under concurrent async tasks; cleared on exit |
| PostgreSQL `FORCE ROW LEVEL SECURITY` (`20261203_0004`) | **Implemented (Offline SQL Verified)** | Live PostgreSQL execution **BLOCKED** locally (no Postgres/Docker) |

## 2. Tenant Context Lifecycle

1. `require_authenticated_user` validates the `HttpOnly` session cookie (`401` on failure).
2. `require_tenant_context` parses the requested `organization_id` selector (`422` on invalid UUID).
3. `set_postgres_tenant_context` executes `SELECT set_config('app.current_organization_id', :org_id, true)` (`is_local=true`, transaction-local so pooled connections never leak state across transactions).
4. `resolve_tenant_context` verifies:
   - **Customer accounts:** Active `User`, active `Organization`, active `OrganizationMembership`, `organization`-scoped `Role`, and `RolePermission`.
   - **Internal accounts:** Active `User`, active `Organization`, internal support global role (`product_support_engineer` or `support_manager`), **and** an active, non-revoked, non-expired `OrganizationSupportGrant` for that organization. Global roles alone never grant tenant access.
5. `bind_tenant_context` binds `TenantContext` to a coroutine-local `ContextVar` and clears it in `finally:`.

## 3. Repository Query Requirements

- Every customer-scoped repository inherits `TenantScopedRepository` (`app/repositories/tenancy.py`) and accepts `tenant_context: TenantContext` explicitly.
- Missing `TenantContext` raises `DomainValidationError`; implicit unscoped queries or fallback to querying all organizations are forbidden.

## 4. PostgreSQL Row-Level Security (RLS) & Pool Safety

- Migration `20261203_0004` enables and forces (`ENABLE` + `FORCE ROW LEVEL SECURITY`) tenant policies on `organization_memberships` and `organization_support_grants`.
- Migration `20261203_0005` enables and forces (`ENABLE` + `FORCE ROW LEVEL SECURITY`) tenant policies on `tickets` and `customer_ticket_events`.
- Migration `20261203_0006` enables and forces (`ENABLE` + `FORCE ROW LEVEL SECURITY`) tenant policies on `ticket_messages` and `ticket_activity_events`, plus a `FOR SELECT` self-grant lookup policy on `organization_support_grants` keyed by `app.current_user_id` for internal multi-org ticket queue resolution.
- Migration `20261204_0008` enables and forces (`ENABLE` + `FORCE ROW LEVEL SECURITY`) tenant isolation on `investigation_evidence` using `app.current_organization_id`.
- Policies use `NULLIF(current_setting('app.current_organization_id', true), '')::uuid`, denying all reads and writes when the transaction-local variable is unset or empty.
- **Operational Requirement:** The runtime application database role must **not** hold `SUPERUSER` or `BYPASSRLS` privileges.
- **Limitation:** Live PostgreSQL RLS verification (`test_postgres_rls_enforces_tenant_isolation_for_non_owner_role`) remains unexecuted until a PostgreSQL 16+ instance is available.
