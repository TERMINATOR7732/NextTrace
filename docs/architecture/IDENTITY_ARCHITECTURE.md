# NextTrace Identity, Organization & Role Architecture

## 1. Implementation Status (M01.1)

| Capability | Status | Notes |
|---|---|---|
| User identity model (`users`) | **Implemented (M01.1)** | Canonical email, account type, lifecycle status; no password/auth fields |
| Organization model (`organizations`) | **Implemented (M01.1)** | Unique normalized slug, lifecycle status |
| Membership model (`organization_memberships`) | **Implemented (M01.1)** | Links customer user + organization + organization-scoped role |
| Normalized role & permission catalog | **Implemented (M01.1)** | 5 roles, 13 permissions, deterministic idempotent seeding |
| Global internal role assignments (`user_global_roles`) | **Implemented (M01.1)** | Strictly restricted to `internal` users and `global_internal` roles |
| Authentication (Argon2id, sessions, login) | **Planned (M01.2+)** | Not implemented in M01.1 |
| RBAC enforcement middleware / dependencies | **Planned (M01.2+)** | Not implemented in M01.1 |
| PostgreSQL Row-Level Security (RLS) | **Planned (M01.2+)** | Evaluated alongside session tenant context |

## 2. Two-Population Identity Model

NextTrace separates identities into two mutually exclusive account types (`AccountType`):
- **`internal`:** Employees of the NextTrace operating company (`platform_admin`, `support_manager`, `product_support_engineer`). They receive roles exclusively via `user_global_roles` and cannot hold customer organization memberships.
- **`customer`:** External users belonging to one or more customer organizations (`customer_admin`, `customer_user`). They receive roles exclusively via `organization_memberships` and cannot hold global internal roles.

## 3. Lifecycle Status Semantics

Authorization in future milestones must verify **all three** lifecycle layers independently:
1. **User status (`users.status`):** `active`, `suspended`, `disabled`. Only `active` accounts are eligible for future authentication.
2. **Organization status (`organizations.status`):** `active`, `suspended`, `disabled`. Requests scoped to a non-active organization must be denied.
3. **Membership status (`organization_memberships.status`):** `invited`, `active`, `suspended`, `removed`. Only `active` memberships grant access to an organization.

`is_effective_membership(user, organization, membership)` (`app/services/validators.py`) enforces that all three are `active` and explicitly linked.

## 4. Global vs. Organization-Scoped Roles

| Role Key | Scope | Intended Population |
|---|---|---|
| `platform_admin` | `global_internal` | Internal platform administrators |
| `support_manager` | `global_internal` | Internal support managers |
| `product_support_engineer` | `global_internal` | Internal PSEs |
| `customer_admin` | `organization` | Customer organization admins |
| `customer_user` | `organization` | Customer end users |

## 5. Future Authentication & Tenant Context Integration (M01.2+)

When authentication and RBAC enforcement are added in subsequent M01 sub-milestones:
- Password credentials (Argon2id) will live in a dedicated credential table/column managed by the `identity` module.
- Server-managed opaque sessions will bind `user_id` (and for customer sessions, verified active `organization_id` context).
- Browser-supplied `organization_id` headers or parameters will only select among organizations for which the authenticated user holds an `active` membership (or an authorized internal support scope).
