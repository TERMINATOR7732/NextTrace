# Identity, Organization & RBAC Database Schema

## 1. Overview (Migration `20261203_0002`)

M01.1 introduces seven normalized tables in `apps/api/migrations/versions/20261203_0002_m01_1_identity_org_roles.py` (revising M00 baseline `20261203_0001`).

## 2. Canonical Design Choices

- **Single Canonical Email Field (`users.email`):** Emails are trimmed, lowercased, and format-validated at the application boundary (`normalize_and_validate_email`), backed by `UNIQUE (email)` and `CHECK (email = lower(email))`. Maintaining a single canonical column avoids drift between separate raw and normalized email columns.
- **Constrained Strings over Native PostgreSQL Enums:** Lifecycle (`status`, `account_type`, `scope`) columns use `VARCHAR(32)` with named `CHECK` constraints (`ck_<table>_<field>_valid`) rather than PostgreSQL `CREATE TYPE ... AS ENUM`, simplifying future Alembic upgrades and downgrades.
- **Deletion Integrity (`ON DELETE RESTRICT`):** `user_global_roles` and `organization_memberships` use `ON DELETE RESTRICT` for `user_id`, `organization_id`, and `role_id` so identity and tenant history cannot be silently cascade-deleted.

## 3. Tables & Key Constraints

| Table | Primary Key | Key Unique / Check Constraints | Indexes |
|---|---|---|---|
| `users` | `id` (UUID) | `uq_users_email`, `account_type_valid`, `status_valid`, `email_lowercase` | `ix_users_account_type_status` |
| `organizations` | `id` (UUID) | `uq_organizations_slug`, `status_valid`, `slug_lowercase` | `ix_organizations_status` |
| `roles` | `id` (UUID) | `uq_roles_key`, `scope_valid` | `ix_roles_scope` |
| `permissions` | `id` (UUID) | `uq_permissions_key` | `ix_permissions_domain` |
| `role_permissions` | `(role_id, permission_id)` | FKs with `ON DELETE CASCADE` | PK index |
| `user_global_roles` | `id` (UUID) | `uq_user_global_roles_user_id_role_id` | `ix_user_global_roles_user_id`, `ix_user_global_roles_role_id` |
| `organization_memberships` | `id` (UUID) | `uq_org_memberships_org_user`, `status_valid` | `ix_org_memberships_org_status`, `ix_org_memberships_user_status`, `ix_org_memberships_role_id` |

## 4. Seeded Permission Catalog (13 Permissions)

- **Platform (`platform.*`):** `platform.organizations.read`, `platform.organizations.manage`, `platform.users.read`, `platform.users.manage`
- **Support (`support.*`):** `support.tickets.read`, `support.tickets.manage`, `support.internal_notes.read`, `support.diagnostics.execute`, `support.incidents.manage`, `support.analytics.read`
- **Customer (`customer.*`):** `customer.tickets.create`, `customer.tickets.read`, `customer.members.manage`

Seeding uses deterministic UUIDv5 identifiers derived from role/permission keys and `ON CONFLICT DO NOTHING` so re-running is idempotent and preserves administrator customizations.
