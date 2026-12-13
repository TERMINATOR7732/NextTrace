# NextTrace M16.1 — Product Experience Audit & Acceptance Report

## 1. Audit Overview

This audit evaluates the NextTrace platform end-to-end across all five user roles (`Platform Admin`, `Support Manager`, `Product Support Engineer`, `Customer Admin`, `Customer User`), real PostgreSQL 16 (`NOBYPASSRLS`) persistence, live FastAPI endpoints, React/TypeScript/Tailwind UI surfaces, dark mode, and responsive viewports.

---

## 2. Complete Application Route & Screen Inventory

| Route | Component | Intended Audience | Route Guard / Permission | Primary API Dependencies | Status |
|---|---|---|---|---|---|
| `/` | `FoundationOverviewPage` | Public / All | Unauthenticated & Authenticated | None (reads `AuthContext`) | Updated & Verified |
| `/system-status` | `SystemStatusPage` | Public / All | Unauthenticated & Authenticated | `GET /api/v1/health`, `GET /api/v1/ready` | Verified |
| `/login` | `LoginPage` | Unauthenticated | Public (redirects authenticated users role-aware) | `POST /api/v1/auth/login`, `GET /api/v1/auth/me` | Fixed & Verified |
| `/portal` | `CustomerDashboardPage` | Customer (`customer_admin`, `customer_user`) | `ProtectedRoute` (`account_type === 'customer'`, active org) | `GET /api/v1/organizations/{org_id}/tickets` | Enhanced & Verified |
| `/portal/tickets/new` | `CreateTicketPage` | Customer (`customer_admin`, `customer_user`) | `ProtectedRoute` | `POST /api/v1/organizations/{org_id}/tickets`, `POST /api/v1/organizations/{org_id}/tickets/{id}/attachments` | Verified |
| `/portal/tickets/:ticketId` | `TicketDetailPage` | Customer (`customer_admin`, `customer_user`) | `ProtectedRoute` | `GET /api/v1/organizations/{org_id}/tickets/{id}`, attachment endpoints | Verified |
| `/portal/incidents` | `CustomerIncidentsPage` | Customer (`customer_admin`, `customer_user`) | `ProtectedRoute` | `GET /api/v1/organizations/{org_id}/incidents/updates` | Refined & Verified |
| `/portal/knowledge` | `CustomerKnowledgePage` | Customer (`customer_admin`, `customer_user`) | `ProtectedRoute` | `GET /api/v1/organizations/{org_id}/knowledge/articles`, feedback POST | Verified |
| `/notifications` | `NotificationsInboxPage` | All Authenticated Users (Customer & Internal) | `AuthenticatedRoute` (`user != null`) | `GET /api/v1/notifications`, `POST /api/v1/notifications/{id}/read`, `POST /api/v1/notifications/read-all` | Fixed & Verified |
| `/notifications/preferences` | `NotificationPreferencesPage` | All Authenticated Users (Customer & Internal) | `AuthenticatedRoute` (`user != null`) | `GET /api/v1/notifications/preferences`, `PUT /api/v1/notifications/preferences` | Fixed & Verified |
| `/internal` | `InternalWorkbenchPage` | PSE, Support Manager | `InternalRoute` (`support.tickets.read`) | `GET /api/v1/internal/tickets` | Verified |
| `/internal/tickets` | `InternalQueuePage` | PSE, Support Manager | `InternalRoute` (`support.tickets.read`) | `GET /api/v1/internal/tickets`, view filters | Verified |
| `/internal/tickets/:ticketId` | `InternalTicketWorkspacePage` | PSE, Support Manager | `InternalRoute` (`support.tickets.read`) | `GET /api/v1/internal/tickets/{id}`, messages, assignment, status, priority, evidence, diagnostics, SLA, KB links | Refined & Verified |
| `/internal/agents` | `InternalAgentsPage` | PSE, Support Manager, Platform Admin | `InternalRoute` (`support.diagnostics.execute` or `platform.users.manage`) | `GET /api/v1/internal/agents`, `POST /api/v1/internal/agents/enrollment-codes`, revoke | Fixed & Verified |
| `/internal/sla` | `InternalSlaAdminPage` | PSE, Support Manager, Platform Admin (requires org grant) | `InternalRoute` (`support.sla.read`) | `GET/POST /api/v1/internal/organizations/{org_id}/sla/*`, `GET /api/v1/internal/escalations` | Refined & Verified |
| `/internal/incidents` | `InternalIncidentsPage` | PSE, Support Manager, Platform Admin | `InternalRoute` (`support.incidents.read`) | `GET/POST /api/v1/internal/incidents` | Refined & Verified |
| `/internal/incidents/:incidentId` | `InternalIncidentDetailPage` | PSE, Support Manager, Platform Admin | `InternalRoute` (`support.incidents.read`) | `GET /api/v1/internal/incidents/{id}`, transitions, customer updates, PIR | Refined & Verified |
| `/internal/problems` | `InternalProblemsPage` | PSE, Support Manager, Platform Admin | `InternalRoute` (`support.problems.read`) | `GET/POST /api/v1/internal/problems` | Refined & Verified |
| `/internal/problems/:problemId` | `InternalProblemDetailPage` | PSE, Support Manager, Platform Admin | `InternalRoute` (`support.problems.read`) | `GET/PATCH /api/v1/internal/problems/{id}`, transitions | Refined & Verified |
| `/internal/knowledge` | `InternalKnowledgePage` | PSE, Support Manager, Platform Admin | `InternalRoute` (`support.knowledge.read`) | `GET/POST /api/v1/internal/knowledge/articles` | Refined & Verified |
| `/internal/knowledge/:articleId` | `InternalArticleDetailPage` | PSE, Support Manager, Platform Admin | `InternalRoute` (`support.knowledge.read`) | `GET /api/v1/internal/knowledge/articles/{id}`, revisions, review/publish | Verified |
| `/internal/runbooks` | `InternalRunbooksPage` | PSE, Support Manager, Platform Admin | `InternalRoute` (`support.runbooks.read`) | `GET/POST /api/v1/internal/runbooks` | Verified |
| `/internal/runbooks/:runbookId` | `InternalRunbookDetailPage` | PSE, Support Manager, Platform Admin | `InternalRoute` (`support.runbooks.read`) | `GET /api/v1/internal/runbooks/{id}`, start session | Verified |
| `/internal/runbook-sessions/:sessionId` | `RunbookExecutionPage` | PSE, Support Manager, Platform Admin | `InternalRoute` (`support.runbooks.read`) | `GET/POST /api/v1/internal/runbook-sessions/{id}/*` | Verified |
| `/internal/admin` | `AdminOverviewPage` | Platform Admin | `PlatformAdminRoute` (`platform_admin`) | `GET /api/v1/internal/admin/summary` | Verified |
| `/internal/admin/organizations` | `AdminOrganizationsPage` | Platform Admin | `PlatformAdminRoute` (`platform_admin`) | `GET/POST /api/v1/internal/admin/organizations` | Verified |
| `/internal/admin/users` | `AdminUsersPage` | Platform Admin | `PlatformAdminRoute` (`platform_admin`) | `GET /api/v1/internal/admin/users` | Enhanced & Verified |
| `/internal/admin/support-grants` | `AdminSupportGrantsPage` | Platform Admin | `PlatformAdminRoute` (`platform_admin`) | `GET/POST /api/v1/internal/admin/support-grants`, revoke | Verified |
| `/internal/operations` | `OperationsDashboardPage` | Platform Admin | `PlatformAdminRoute` (`platform_admin`) | `GET /api/v1/internal/operations/health` | Verified |
| `*` | `NotFoundPage` | All | Fallback | None | Verified |

---

## 3. Root-Cause Findings & Fixes Implemented

### A. Backend & PostgreSQL RLS Fixes
1. **Cross-actor `notification_outbox` RLS insert failure (Critical):**
   - *Cause:* Migration `20261207_0015_m12_notifications.py` created `notification_outbox_isolation_policy` with `FOR ALL` requiring `recipient_user_id = current_setting('app.current_user_id')`. Whenever Actor A created a domain mutation triggering an outbox notification for Recipient B (e.g., PSE replying to a customer, customer creating a ticket notifying staff, or KB review assignment), PostgreSQL rejected the insert under `NOBYPASSRLS` (`InsufficientPrivilege`).
   - *Fix:* Added reversible Alembic migration `apps/api/migrations/versions/20261213_0018_m16_1_outbox_insert_rls.py` splitting `notification_outbox` RLS into granular `SELECT`, `INSERT`, `UPDATE`, and `DELETE` policies: same-tenant or authenticated internal actors can enqueue outbox items while reads, updates, deletes, and cross-tenant/missing-context inserts remain strictly fail-closed.
   - *Tests Added:* Extended `test_postgres_fastapi_workflows.py` (verifies Customer receives PSE reply notification end-to-end through PostgreSQL + FastAPI) and `test_postgres_rls_and_migrations.py` (verifies cross-tenant `INSERT INTO notification_outbox` is rejected with `ProgrammingError`).
2. **Alembic downgrade roundtrip test constraint violation:**
   - *Cause:* `apps/api/tests/test_database.py` ran `alembic downgrade base` after integration tests without clearing domain rows created by later migrations (`evidence_added` rows violating M03's narrower `CHECK` constraint).
   - *Fix:* Updated `test_database.py` to expect head `20261213_0018` and call `reset_database_data(admin_url)` before `command.downgrade(..., "base")`.

### B. Role-Aware Routing, Guards & Navigation Fixes
1. **`Platform Admin` post-login redirect to 403 `/internal`:**
   - *Cause:* `LoginPage.tsx` routed all `internal` users unconditionally to `/internal`, even though `PLATFORM_ADMIN` holds governance and administration permissions without `support.tickets.read`.
   - *Fix:* Added `apps/web/src/features/auth/routeAccess.ts` with `resolveDefaultRouteForUser`, `canUserAccessInternalPath`, and `resolvePostLoginTarget`. `Platform Admin` now lands directly on `/internal/admin`, while `PSE` and `Support Manager` land on `/internal`, and `Customer Admin` / `Customer User` land on `/portal`.
2. **`/notifications` & `/notifications/preferences` inaccessible to internal staff:**
   - *Cause:* Both routes were nested under `<ProtectedRoute />`, which blocks `account_type !== 'customer'`.
   - *Fix:* Created `apps/web/src/features/auth/AuthenticatedRoute.tsx` and moved notification routes under `<AuthenticatedRoute />`. Both customer and internal users now access `/notifications` and `/notifications/preferences`.
3. **Permission-aligned internal route gating:**
   - *Cause:* `<InternalRoute />` previously required `support.tickets.read` on every `/internal/*` child route, blocking `Platform Admin` from governance sections (`/internal/agents`, `/internal/problems`, `/internal/knowledge`, `/internal/runbooks`, `/internal/sla`) allowed by backend RBAC.
   - *Fix:* Updated `InternalRoute.tsx` and `router.tsx` to enforce exact backend permissions per route group, and added recovery `Return to Assigned Workspace` buttons to `InternalRoute` and `ProtectedRoute` denial views. Updated stale M02 text in `ProtectedRoute.tsx` and stale M00 placeholder copy on `/` (`FoundationOverviewPage.tsx`).

### C. UI/UX, Dark Mode & Interaction Refinements
1. **Eliminated residual blue/sky/purple accents & dark-mode glitches:**
   - Unified `ErrorBoundary.tsx`, `NotificationBell.tsx`, `NotificationsInboxPage.tsx`, `CustomerIncidentsPage.tsx`, `ticketDisplay.ts`, `InternalTicketWorkspacePage.tsx`, `InternalKnowledgePage.tsx`, `TicketDiagnosticsSection.tsx`, `TicketSlaPanel.tsx`, and `InvestigationEvidenceSection.tsx` onto the neutral charcoal (`zinc`), `emerald`, `amber`, and `rose` palette with complete `dark:` variants.
   - Fixed permanently tinted table row and button classes (`dark:bg-slate-800/50`) in `InternalIncidentsPage.tsx`, `InternalProblemsPage.tsx`, `InternalAgentsPage.tsx`, `InternalIncidentDetailPage.tsx`, and `InvestigationEvidenceSection.tsx`.
   - Fixed missing dark styling on error alerts across internal incident and problem detail pages.
2. **Interaction improvements:**
   - `CustomerDashboardPage.tsx`: Added live client-side ticket search (`reference`, `title`, `product_service`) with clear-filters recovery while preserving status filtering and pagination contracts.
   - `AdminUsersPage.tsx`: Added clickable rows and an `Inspect` detail panel showing full user identity, account type, status, global roles, and organization memberships cleanly.
   - `InternalSlaAdminPage.tsx`: Added an informative `EmptyState` (`No active organization support grants`) when the user has zero organization support grants, plus direct navigation to `Support Grant Management` for Platform Admins.
   - `NotificationBell.tsx`: Constrained mobile dropdown width (`max-w-[calc(100vw-2rem)]`) to prevent clipping on narrow `360px` screens.

---

## 4. End-to-End Live Verification Summary (Zero API Mocks)

All five roles were tested interactively in Playwright Chromium against real PostgreSQL 16 + FastAPI (`127.0.0.1:8000`) + Vite (`127.0.0.1:5173`):
- **Health & Readiness:** `GET /api/v1/health` and `GET /api/v1/ready` returned HTTP 200 JSON both directly against FastAPI and via Vite proxy.
- **Role 1 (`Platform Admin`):** Auto-landed on `/internal/admin`, blocked on `/internal` and `/portal` with workspace recovery CTA, created secondary org (`Beta Systems`) via UI, inspected user details on `/internal/admin/users`, viewed grants and operations health, accessed `/notifications`, and saw the clean empty state on `/internal/sla`.
- **Role 2 (`Customer User`):** Auto-landed on `/portal`, verified search filtering, blocked on `/internal` and `/internal/admin`, verified empty-form validation feedback, created a ticket with `.log` attachment upload, viewed `/portal/incidents`, `/portal/knowledge`, `/notifications`, and verified sign-out invalidated `/api/v1/auth/me` (`401`).
- **Role 3 (`Customer Admin`):** Auto-landed on `/portal`; verified HTTP 403 rejection when attempting to query `Beta Systems` tickets or internal admin APIs.
- **Role 4 (`Product Support Engineer`):** Auto-landed on `/internal`, denied `/internal/admin`, opened the live customer ticket workspace, assigned ticket, updated priority, posted internal-only note + customer-visible reply + internal investigation evidence, verified customer ticket view renders the customer reply and attachment while excluding both the internal note and investigation evidence, accessed `/notifications`, incidents, problems, agents, knowledge articles, and runbooks.
- **Role 5 (`Support Manager`):** Auto-landed on `/internal`, denied `/internal/admin`, accessed `/internal/sla` with Acme Corporation's seeded business calendar, SLA policy, and ticket SLA summary.
- **Responsive & Theme Matrix:** Checked desktop (`1440×900` Light & Dark), laptop (`1280×800`), tablet (`768×1024`), and mobile (`390×844`, `360×800`) across 37 captured screens with zero horizontal overflow (`scrollWidth <= innerWidth`), zero console errors, and zero uncaught page errors.

---

## 5. Screenshot Index

All live captures are indexed in [docs/ui-preview/m16-1/README.md](ui-preview/m16-1/README.md).
