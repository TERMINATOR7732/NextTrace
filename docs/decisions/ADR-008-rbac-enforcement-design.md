# ADR-008: Backend-Only Authoritative RBAC Enforcement

- **Status:** Approved
- **Date:** 2026-12-03
- **Milestone:** M01.3

## 1. Context

With M01.1 (identity, organizations, memberships, roles, permissions) and M01.2 (Argon2id + opaque server sessions) complete, NextTrace needs an enforceable RBAC layer that cleanly separates global internal roles from organization-scoped customer roles and prevents privilege escalation.

## 2. Decision

**Approved decision:**
1. Implement a dedicated `app/authorization/` package with pure, deny-by-default policy functions (`policies.py`), authoritative database resolution (`service.py`), and reusable FastAPI dependencies (`dependencies.py`).
2. Perform authoritative database lookups per request without introducing an authorization cache in M01.3.
3. Require explicit `PermissionMatchMode.ALL` or `PermissionMatchMode.ANY` semantics on multi-role/multi-permission checks, rejecting empty sets, unknown permission keys, and wildcards.
4. Record `authz_denied` events in `auth_audit_events` safely (audit failures never grant access).

## 3. Alternatives Considered

1. **In-Memory Role/Permission Caching on Session Creation:** Rejected for M01.3 because role changes, membership removals, and organization suspensions must take effect immediately without distributed cache invalidation complexity.
2. **Inline Role Checks in Route Handlers:** Rejected because scattering `if role == ...` checks across endpoints leads to inconsistent denial codes, missing audit records, and privilege-escalation gaps.

## 4. Consequences

- **Positive:** Immediate enforcement of role, membership, and organization status changes; consistent `401`/`403`/`422` semantics; zero wildcard or header-spoofing risks.
- **Negative:** Each authorized request executes a small indexed query against `user_global_roles` or `organization_memberships`.

## 5. Unresolved Considerations (Requires Evaluation in M01.4+)

- **Database-Level RLS Integration:** M01.4 will evaluate binding `AuthorizationSubject.organization_context.organization_id` to transaction-local PostgreSQL RLS settings (`SET LOCAL app.current_organization_id`).
