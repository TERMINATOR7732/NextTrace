# M16 Real Authenticated UI Preview

All screenshots in `docs/ui-preview/m16/` were captured against the **live local stack** (PostgreSQL 16.6 + FastAPI `http://127.0.0.1:8000` + Vite `http://127.0.0.1:5173`) with **zero Playwright route mocks**.

## Verification Methodology
1. **Live Authentication:** Real Argon2id sign-in via `/login`, issuing server-managed `HttpOnly` session cookies and CSRF tokens.
2. **Real PostgreSQL RLS:** Application connected via non-superuser `nexttrace_app` (`NOBYPASSRLS`) with transaction-local `app.current_organization_id` and `app.current_user_id`.
3. **Role & Tenant Isolation Verified:**
   - **Platform Admin (`admin@nexttrace.local`):** Verified `/internal/admin`, `/internal/admin/organizations` (created a live organization via the UI), `/internal/admin/users`, `/internal/admin/support-grants`, `/internal/operations`, and logout.
   - **Product Support Engineer (`pse@nexttrace.local`):** Verified `/internal`, `/internal/tickets`, `/internal/tickets/:id` (confirmed internal-only engineering notes are visible to PSE), `/internal/incidents`, `/internal/problems`, `/internal/sla`, `/internal/knowledge`, and `/notifications`.
   - **Customer Admin (`customer.admin@acme.local`):** Verified `/portal`, `/portal/tickets/new`, `/portal/tickets/:id` (confirmed public reply is visible and `INTERNAL ONLY` notes are excluded), `/portal/knowledge` (confirmed `customer_visible` article is shown and `internal_only` article is excluded), and confirmed `/internal/admin` access is denied.

## Remaining Limitations
- Diagnostic Agent container execution requires Docker, which is not installed on this workstation; sandboxed execution remains verified via fail-closed tests.
