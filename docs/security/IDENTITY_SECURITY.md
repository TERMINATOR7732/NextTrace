# NextTrace Identity & Multi-Tenant Security

## 1. Defense Layers: Data Model vs. Application vs. Database

M01.1 establishes **tenant-aware data modeling**. It does **not** yet implement application-level RBAC enforcement or database-level Row-Level Security (RLS):

1. **Tenant-Aware Data Modeling (Implemented in M01.1):** Explicit `organization_id` foreign keys, unique `(organization_id, user_id)` constraints, `ON DELETE RESTRICT` referential integrity, and role-scope separation (`global_internal` vs `organization`).
2. **Application-Level Authorization (Planned M01.2+):** FastAPI dependencies resolving authenticated server sessions, checking `is_effective_membership(...)`, verifying role permissions, and scoping every service/repository call by verified `organization_id`.
3. **Database-Enforced Tenant Isolation / PostgreSQL RLS (Planned M01.2+):** Transaction-local `SET LOCAL app.current_organization_id` paired with PostgreSQL RLS policies as defense-in-depth against missed `WHERE` predicates.

## 2. Enforced Role-Scope & Account-Type Invariants

`app/services/validators.py` and service boundaries enforce:
- `customer` accounts **cannot** be assigned `global_internal` roles (`RoleScopeViolationError`).
- `internal` accounts **cannot** be assigned `organization` membership roles (`RoleScopeViolationError`).
- `organization`-scoped roles **cannot** be assigned via `user_global_roles`.
- `global_internal` roles **cannot** be assigned via `organization_memberships`.
- Customer roles (`customer_admin`, `customer_user`) are seeded strictly with `customer.*` permissions (`customer.tickets.create`, `customer.tickets.read`, `customer.members.manage`) and never receive `support.*` or `platform.*` permissions.

## 3. Credential & Bootstrap Safety

- No password columns, hashes, or authentication endpoints exist in M01.1.
- No default `platform_admin` user or hardcoded bootstrap password is created by migrations or seeders.
- Seeded catalog entries (`roles`, `permissions`, `role_permissions`) contain zero PII or secrets.

## 4. Known Limitations in M01.1

- Role-scope compatibility between `users.account_type` and `roles.scope` across foreign tables (`user_global_roles` and `organization_memberships`) is enforced in the Python service/validator layer because standard PostgreSQL `CHECK` constraints cannot reference columns in other tables without triggers (deliberately avoided per M01.1 conventions).
- Live PostgreSQL execution of migration `20261203_0002` remains blocked until a PostgreSQL 16+ instance is available.
