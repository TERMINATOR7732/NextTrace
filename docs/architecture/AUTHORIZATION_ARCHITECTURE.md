# NextTrace RBAC Authorization Architecture

## 1. Overview (M01.3)

NextTrace enforces Role-Based Access Control (RBAC) exclusively on the backend (`apps/api/app/authorization/`). Browser UI visibility, request headers, query parameters, and JSON role fields are never trusted as authorization proof.

## 2. Role & Permission Resolution

1. **Authentication First:** Every protected endpoint resolves the authenticated principal via `require_authenticated_user` (`get_current_auth_context`), verifying the opaque `HttpOnly` session cookie and active `User` account status (`401` on failure).
2. **Global Internal Roles (`AccountType.INTERNAL`):**
   - Resolved via `resolve_global_authorization(session, user=user)` by joining `user_global_roles` -> `roles` (`scope = 'global_internal'`) -> `role_permissions` -> `permissions`.
   - Customer accounts always resolve to empty global roles and permissions.
3. **Organization-Scoped Roles (`AccountType.CUSTOMER`):**
   - Resolved via `resolve_organization_authorization(session, user=user, organization_id=org_id)` by joining `organization_memberships` (`status = 'active'`) -> `organizations` (`status = 'active'`) -> `roles` (`scope = 'organization'`) -> `role_permissions` -> `permissions`.
   - Internal accounts do not inherit customer organization memberships; membership in Organization A never grants permissions in Organization B.

## 3. Explicit Policy Semantics & Deny-by-Default

- All policy functions in `app/authorization/policies.py` deny by default:
  - Empty role or permission lists return `False`.
  - Unknown permission keys and wildcard `"*"` return `False`.
  - `PermissionMatchMode.ALL` vs `PermissionMatchMode.ANY` must be specified explicitly.

## 4. FastAPI Dependency Usage

```python
from fastapi import APIRouter, Depends
from app.authorization import (
    AuthorizationSubject,
    PermissionMatchMode,
    require_authenticated_user,
    require_global_role,
    require_organization_membership,
    require_permission,
)
from app.models.enums import RoleKey

router = APIRouter()

@router.get("/internal/admin-check")
def admin_only(
    subject: AuthorizationSubject = Depends(require_global_role(RoleKey.PLATFORM_ADMIN)),
):
    return {"user_id": str(subject.user_id)}

@router.post("/orgs/{organization_id}/tickets")
def create_org_ticket(
    subject: AuthorizationSubject = Depends(
        require_permission("customer.tickets.create", organization_scoped=True)
    ),
):
    return {"org_id": str(subject.organization_context.organization_id)}
```

## 5. Denial & Audit Behavior

- Unauthenticated, expired, revoked, or inactive-user requests return `401`.
- Authenticated requests failing role, membership, or permission checks return `403` with a uniform `"Insufficient permissions"` message (no role, org, or permission internals leaked) and record an `authz_denied` event in `auth_audit_events`.
- Audit persistence failures are logged and rolled back safely without ever granting access.

## 6. Integration Expectations for M01.4 (Tenant Isolation)

M01.3 enforces RBAC and organization membership checks at the API/service boundary. M01.4 will build on `AuthorizationSubject.organization_context` to enforce database-level tenant isolation (including PostgreSQL Row-Level Security evaluation) and cross-tenant data protection across future domain modules.

## 7. M03 Internal Ticket Endpoint Permissions

All `/api/v1/internal/*` routes require `AccountType.INTERNAL` plus an active `OrganizationSupportGrant` for target organizations:

| Endpoint | Required Permission(s) | Additional Policy |
|---|---|---|
| `GET /api/v1/internal/workbench/summary` | `support.tickets.read` | Aggregates counts strictly within active support grants |
| `GET /api/v1/internal/tickets` | `support.tickets.read` | Scoped to active support grants; `view=my_queue` enforces session user ID |
| `GET /api/v1/internal/tickets/{id}` | `support.tickets.read` | `404` for out-of-scope orgs; `403` if no active grants |
| `GET /api/v1/internal/tickets/{id}/activity` | `support.tickets.read` | `internal_only` events require `support.internal_notes.read` |
| `GET /api/v1/internal/assignees` | `support.tickets.manage` | Returns active internal PSEs/Managers only |
| `PATCH /api/v1/internal/tickets/{id}/assignment` | `support.tickets.manage` + CSRF | Target must be active internal PSE/Manager |
| `PATCH /api/v1/internal/tickets/{id}/status` | `support.tickets.manage` + CSRF | `closed -> open` requires `RoleKey.SUPPORT_MANAGER` |
| `PATCH /api/v1/internal/tickets/{id}/priority` | `support.tickets.manage` + CSRF | Records `priority_changed` internal event |
| `POST /api/v1/internal/tickets/{id}/messages` | `support.tickets.manage` + CSRF | `internal_note` also requires `support.internal_notes.read` |
| `GET /api/v1/internal/tickets/{id}/evidence` | `support.tickets.read` + `support.internal_notes.read` | Internal-only; customers denied (`403`) |
| `POST /api/v1/internal/tickets/{id}/evidence` | `support.tickets.manage` + `support.internal_notes.read` + CSRF | Secret-redacted; records `evidence_added` event |
| `GET /api/v1/internal/tickets/{id}/evidence/{ev_id}` | `support.tickets.read` + `support.internal_notes.read` | Scoped by both `organization_id` and `ticket_id` (`404` otherwise) |
| `PATCH /api/v1/internal/tickets/{id}/evidence/{ev_id}` | `support.tickets.manage` + `support.internal_notes.read` + CSRF | `extra="forbid"` prevents org/ticket reassignment |
| `GET /api/v1/internal/tickets/{id}/timeline` | `support.tickets.read` | Paginated chronological timeline; internal events require `support.internal_notes.read` |
