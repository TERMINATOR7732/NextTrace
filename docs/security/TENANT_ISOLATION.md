# Multi-Tenant Isolation Architecture

## 1. Core Principle

NextTrace serves multiple external customer organizations from a shared PostgreSQL cluster and FastAPI application. **Tenant isolation is a security invariant enforced on the backend, never a UI convention.**

## 2. Mandatory Isolation Rules (M01+)

1. **Explicit Organization Ownership:** Every tenant-owned table (tickets, comments, diagnostic evidence, SLA policies, attachments) must carry a non-nullable `organization_id` foreign key.
2. **Server-Derived Tenant Context:** The active `organization_id` must be resolved exclusively from the authenticated server-side session and verified organization membership record.
3. **Zero Trust in Browser Identifiers:** Client-supplied `organization_id` values in URL paths, query strings, headers, or JSON bodies may only select among organizations the authenticated principal is already authorized to access—never establish authorization on their own.
4. **Backend Resource Authorization:** Every service/repository call operating on a tenant-owned entity must scope its query with an explicit `organization_id` predicate and verify caller capability.
5. **PostgreSQL Row-Level Security (RLS):** To be evaluated and enabled in M01 as defense-in-depth alongside application-layer scoping (`SET LOCAL app.current_organization_id = ...` per transaction) so a missed `WHERE` clause cannot leak rows across tenants.
6. **Cross-Tenant Relationship Prevention:** Foreign keys and domain invariants must prevent linking a resource in Organization A to an artifact, user, or ticket belonging to Organization B (e.g., composite foreign keys `(organization_id, resource_id)` where appropriate).
7. **Explicit Customer-Facing Schemas:** Customer endpoints must serialize dedicated customer response schemas that exclude internal PSE notes, internal escalation flags, and cross-tenant operational metadata.
8. **Platform Support Separation:** Internal PSE access to customer organizations must use dedicated internal authorization policies, explicit support-session scoping, and mandatory audit logging—never by weakening tenant checks.

## 3. Cross-Tenant Attack Scenarios to Defend Against

| Attack Vector | Mitigation |
|---|---|
| IDOR (guessing UUID/ID of another org's ticket) | Mandatory `organization_id` filter derived from authenticated session + 404/403 uniform denial |
| Forged `X-Organization-ID` header or body field | Membership check against authenticated user/PSE identity before setting request tenant context |
| Cross-tenant foreign key attachment | Composite key validation and service-layer ownership verification |
| Internal note leakage in customer API response | Strict separation of `InternalNote` vs. `CustomerComment` tables and Pydantic response models |
| Unscoped background job / ORM lazy load | Explicit tenant context parameter required by domain services; disable implicit lazy loading |

## 4. Future Verification Tests (M01+)

Every tenant-scoped feature added in M01+ must include automated integration tests proving:
- User in Organization A receives `403`/`404` when reading, updating, or deleting Organization B resources.
- Internal PSE notes are never present in customer-serialized JSON responses.
- Cross-tenant foreign-key references are rejected at the service and database layers.
- PostgreSQL RLS policies block cross-tenant reads even when executed outside the standard service filter.
