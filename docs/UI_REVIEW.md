# NextTrace UI Showcase & Product Experience Review (M15-PREVIEW)

**Reviewed Commit:** `dc31929f84cb1c593e6d56ac1514ebf29735bc8d00dca61ffb19e59fa996f5eb` (`main`)
**CI Baseline:** GitHub Actions Run `48018311971` — all 6 jobs passed
**Local Environment:** FastAPI (`127.0.0.1:8000`) + Vite (`127.0.0.1:5173`); local PostgreSQL and Docker are not installed on this workstation (`GET /api/v1/health` returned `200 OK`; `GET /api/v1/ready` returned `503 not_ready`).

---

## 1. Verified Routes & Screenshots

All screenshots were captured against the live Vite + FastAPI servers using Playwright (`chromium`). Authenticated customer and internal screens were rendered via Playwright API route interception with **synthetic demo data** because PostgreSQL is not running locally.

Screenshot directory:
`C:\Users\Admin\.gemini\antigravity\brain\c53bae9b-94b0-4763-896e-eff45debaed0\scratch\ui_review_screenshots\`

| # | Route | Viewport / Theme | Data Mode | Screenshot |
|---|---|---|---|---|
| 01 | `/` | 1440×900 Light | Live FastAPI + Vite | `01-foundation-overview-light-desktop.png` |
| 02 | `/` | 1440×900 Dark | Live FastAPI + Vite | `02-foundation-overview-dark-desktop.png` |
| 03 | `/system-status` | 1440×900 Light | Live FastAPI (`health=200`, `ready=503`) | `03-system-status-desktop.png` |
| 04 | `/login` | 1440×900 Light | Live FastAPI + Vite | `04-login-light-desktop.png` |
| 05 | `/login` | 1440×900 Dark | Live FastAPI + Vite | `05-login-dark-desktop.png` |
| 06 | `/` | 390×844 Light | Live FastAPI + Vite | `06-foundation-mobile.png` |
| 07 | `/portal` | 1440×900 Light | Synthetic Demo (Playwright) | `07-customer-dashboard-desktop.png` |
| 08 | `/portal/tickets/new` | 1440×900 Light | Synthetic Demo (Playwright) | `08-customer-create-ticket-desktop.png` |
| 09 | `/portal/tickets/:ticketId` | 1440×900 Light | Synthetic Demo (Playwright) | `09-customer-ticket-detail-desktop.png` |
| 10 | `/portal/knowledge` | 1440×900 Light | Synthetic Demo (Playwright) | `10-customer-knowledge-desktop.png` |
| 11 | `/portal` | 390×844 Light | Synthetic Demo (Playwright) | `11-customer-dashboard-mobile.png` |
| 12 | `/internal` | 1440×900 Light | Synthetic Demo (Playwright) | `12-internal-pse-workbench-desktop.png` |
| 13 | `/internal/tickets?view=my_queue` | 1440×900 Light | Synthetic Demo (Playwright) | `13-internal-ticket-queue-desktop.png` |
| 14 | `/internal/tickets/:ticketId` | 1440×900 Light | Synthetic Demo (Playwright) | `14-internal-ticket-workspace-desktop.png` |
| 15 | `/internal/incidents` | 1440×900 Light | Synthetic Demo (Playwright) | `15-internal-incidents-desktop.png` |
| 16 | `/internal/agents` | 1440×900 Light | Synthetic Demo (Playwright) | `16-internal-agents-desktop.png` |
| 17 | `/internal/sla` | 1440×900 Light | Synthetic Demo (Playwright) | `17-internal-sla-admin-desktop.png` |
| 18 | `/internal/knowledge` | 1440×900 Light | Synthetic Demo (Playwright) | `18-internal-knowledge-desktop.png` |
| 19 | `/notifications` | 1440×900 Light | Synthetic Demo (Playwright) | `19-notifications-inbox-desktop.png` |
| 20 | `/internal/tickets/:ticketId` | 390×844 Light | Synthetic Demo (Playwright) | `20-internal-workspace-mobile.png` |

Additional verified routes present in `apps/web/src/routes/router.tsx`:
- `/portal/incidents` (`CustomerIncidentsPage`)
- `/notifications/preferences` (`NotificationPreferencesPage`)
- `/internal/incidents/:incidentId` (`InternalIncidentDetailPage`)
- `/internal/problems` (`InternalProblemsPage`) & `/internal/problems/:problemId` (`InternalProblemDetailPage`)
- `/internal/knowledge/:articleId` (`InternalArticleDetailPage`)
- `/internal/runbooks` (`InternalRunbooksPage`), `/internal/runbooks/:runbookId` (`InternalRunbookDetailPage`), `/internal/runbook-sessions/:sessionId` (`RunbookExecutionPage`)

---

## 2. Existing Design-System Components

Defined under `apps/web/src/components/` and `apps/web/src/styles/tokens.css`:
- **Tokens (`tokens.css`):** CSS custom properties for light & `.dark` themes (`--nt-bg-canvas`, `--nt-bg-surface`, `--nt-bg-subtle`, `--nt-border-hairline`, `--nt-text-primary`, semantic success/warning/danger/info tokens).
- **Layout:** `AppShell` (`apps/web/src/layouts/AppShell.tsx`) with collapsible desktop sidebar, sticky header, context pill, org indicator, `NotificationBell`, theme toggle, and mobile slide-over drawer.
- **Primitives:** `Button`, `PageHeader`, `Panel`, `Badge`, `EmptyState`, `StatePanel` (`ErrorAlert`, loading/empty states), `Table`, `FormControls` (`FormField`, `inputClassName`), `ConfirmDialog`, `ErrorBoundary`.

---

## 3. Screens Working Without PostgreSQL vs Auth/DB-Gated

### Works Directly Against Live FastAPI (No PostgreSQL Required)
- `/` (`FoundationOverviewPage`)
- `/system-status` (`SystemStatusPage` — probes `/api/v1/health` and `/api/v1/ready` live)
- `/login` (`LoginPage` — renders live form; submitting credentials requires PostgreSQL)
- `*` (`NotFoundPage`)

### Requires Authenticated Session + PostgreSQL (or Playwright Demo Interception)
- Customer Portal: `/portal`, `/portal/tickets/new`, `/portal/tickets/:ticketId`, `/portal/incidents`, `/portal/knowledge`
- Notifications: `/notifications`, `/notifications/preferences`
- Internal Engineering & Governance: `/internal`, `/internal/tickets`, `/internal/tickets/:ticketId`, `/internal/agents`, `/internal/sla`, `/internal/incidents`, `/internal/incidents/:incidentId`, `/internal/problems`, `/internal/problems/:problemId`, `/internal/knowledge`, `/internal/knowledge/:articleId`, `/internal/runbooks`, `/internal/runbooks/:runbookId`, `/internal/runbook-sessions/:sessionId`

---

## 4. Visual Inconsistencies
1. **Incomplete Dark Mode Coverage on Internal Feature Pages:** Static scan confirmed 9 feature files still use `bg-white` without `dark:` class overrides:
   - `InternalRoute.tsx`, `ProtectedRoute.tsx`
   - `InternalAgentsPage.tsx`
   - `InternalIncidentsPage.tsx`, `InternalIncidentDetailPage.tsx`
   - `InternalProblemsPage.tsx`, `InternalProblemDetailPage.tsx`
   - `InternalSlaAdminPage.tsx`
   - `InvestigationEvidenceSection.tsx`
2. **Error Boundary Not Wired into Router:** `ErrorBoundary` exists in `apps/web/src/components/ErrorBoundary.tsx`, but `router.tsx` does not pass `errorElement`, so unhandled component errors fall back to React Router's default developer stack-trace screen.
3. **Hardcoded Placeholder Values in `TicketSlaPanel` / `TicketDiagnosticsSection`:** When optional SLA remaining-minutes fields are absent, `NaNm remaining` appears (seen in `14-internal-ticket-workspace-desktop.png`).

---

## 5. Navigation & Discoverability Issues
1. **No Admin/Operations Navigation or Page:** Backend M14 exposes `GET /api/v1/internal/operations/health` for `RoleKey.PLATFORM_ADMIN`, but `AppShell.tsx` and `router.tsx` have no `/internal/operations` page or sidebar link.
2. **No Organization/User/Support-Grant Admin UI:** `platform.users.manage` only reveals `Diagnostic Agents` in the sidebar; there is no UI for creating organizations, assigning global roles, or granting/revoking internal support access (`OrganizationSupportGrant`).
3. **Notification Preferences Hidden from Sidebar:** `/notifications/preferences` is reachable only via the notification bell / `/notifications` page rather than a user-settings menu.

---

## 6. Responsive Issues
- **390px Mobile Header Wrapping (`20-internal-workspace-mobile.png`):** On narrow mobile viewports (`390px`), the `Internal Engineering` context pill and `Sign out` button wrap onto two lines inside the `h-16` sticky header.
- **Data Tables on Mobile:** Wide tables (e.g. `InternalAgentsPage`, `CustomerDashboardPage`) rely on horizontal scroll inside containers; card-stack layouts on `<sm` viewports would improve mobile readability.

---

## 7. Accessibility Issues
- **Mobile Drawer Focus Management:** `AppShell.tsx` closes the mobile drawer on `Escape`, but does not trap keyboard focus inside the open drawer or restore focus to the hamburger button on close.
- **Skip Link & Landmarks:** `Skip to main content` link (`#main-content`) and `aria-label="Primary Navigation"` are properly implemented.

---

## 8. Ranked Recommendations (P0 / P1 / P2)

### P0 — Must Fix Before Production UI Sign-Off
1. Wire `ErrorBoundary` / `errorElement` into `apps/web/src/routes/router.tsx` so unexpected runtime errors render a safe recovery screen instead of React Router's developer stack trace.
2. Add `dark:` surface/border/text classes to the 9 remaining feature files (`InternalAgentsPage`, `InternalIncidentsPage`, `InternalIncidentDetailPage`, `InternalProblemsPage`, `InternalProblemDetailPage`, `InternalSlaAdminPage`, `InvestigationEvidenceSection`, `InternalRoute`, `ProtectedRoute`).

### P1 — High-Value Product Completeness
1. Add a Platform Admin **Operations Health** page (`/internal/operations`) wired to `GET /api/v1/internal/operations/health` showing worker heartbeats, notification queue counts, SLA backlog, and storage availability.
2. Add a Platform Admin **Users, Organizations & Support Grants** management screen so admins do not need CLI/API calls to grant time-bounded PSE organization access.
3. Guard `NaNm remaining` in `TicketSlaPanel` when SLA duration fields are null/unspecified.

### P2 — Polish & Mobile Ergonomics
1. Add `whitespace-nowrap` and compact mobile sizing to the header context badge and `Sign out` button on `<640px` viewports.
2. Add focus-trap + focus-return behavior to the mobile navigation drawer in `AppShell.tsx`.
3. Add a direct link to `/notifications/preferences` in a compact user menu or footer of the notification popover.

---

## 9. M15 Resolution & Verification Summary

All P0, P1, and core P2 findings above were resolved in M15:

### Resolved Issues
- **P0 Router Error Boundary:** Added `apps/web/src/routes/RouteErrorFallback.tsx` and wired `errorElement` into `apps/web/src/routes/router.tsx` (both root and child layout routes inside `AppShell`) with safe recovery (`Reload View`, `Return to Home`), no leaked stack traces, and preserved sidebar navigation. Updated `apps/web/src/components/ErrorBoundary.tsx` with matching recovery actions.
- **P0 Dark Mode Coverage:** Added `dark:` classes across all 9 audited files (`InternalRoute.tsx`, `ProtectedRoute.tsx`, `InternalAgentsPage.tsx`, `InternalIncidentsPage.tsx`, `InternalIncidentDetailPage.tsx`, `InternalProblemsPage.tsx`, `InternalProblemDetailPage.tsx`, `InternalSlaAdminPage.tsx`, `InvestigationEvidenceSection.tsx`) plus `LoginPage.tsx`. Static scan for un-themed `bg-white` across `apps/web/src/features` reports 0 matches.
- **P1 Platform Administration & Operations Experience:**
  - Backend (`apps/api/app/api/v1/endpoints/internal_admin.py`, `apps/api/app/schemas/admin.py`): Added `RoleKey.PLATFORM_ADMIN`-gated endpoints:
    - `GET /api/v1/internal/admin/summary`
    - `GET /api/v1/internal/admin/organizations`
    - `GET /api/v1/internal/admin/users`
    - `GET /api/v1/internal/admin/support-grants`
    - `POST /api/v1/internal/admin/support-grants/{grant_id}/revoke` (CSRF-protected, audited via `support_grant.revoked` with per-organization RLS context)
  - Frontend (`apps/web/src/features/admin/`, `PlatformAdminRoute.tsx`, `AppShell.tsx`, `router.tsx`): Added `/internal/admin`, `/internal/admin/organizations`, `/internal/admin/users`, `/internal/admin/support-grants`, and `/internal/operations` (wired to `/internal/operations/health`).
- **P1 `NaNm remaining` SLA Display Fix:** Extracted `formatDurationSeconds` into `apps/web/src/features/internal/slaDisplay.ts` and updated `TicketSlaPanel.tsx` to handle `null`, `undefined`, `NaN`, `Infinity`, `met`, `breached`, and `paused` states without rendering `NaNm`.
- **P2 Mobile Header & Accessible Drawer:** Updated `AppShell.tsx` with `whitespace-nowrap shrink-0` on the context pill and `Sign out` / `Sign in` button, plus modal dialog semantics (`role="dialog"`, `aria-modal="true"`), focus entry into the drawer, `Tab` / `Shift+Tab` focus trapping, `inert` background content, `Escape` closing, and focus restoration to the hamburger trigger.

### Verification Evidence
- **Frontend:** `eslint .` (0 errors, 0 warnings), `tsc --noEmit` (0 errors), `vitest run` (12 test files, 33 tests passing), `vite build` (clean), and `playwright test` (13 E2E specs passing, including `tests/e2e/platform-admin.spec.ts`).
- **Visual Inspection:** Captured Light and Dark screenshots across `1440×900`, `768×1024`, and `390×844` viewports (using Playwright API mocks for authenticated views) confirming dark-mode contrast, single-row `390px` header, mobile drawer rendering, and zero `NaNm` text.
- **Known Local Limitation:** PostgreSQL and Docker are not installed on the Windows workstation, so live PostgreSQL RLS + Platform Admin API workflows (`tests/test_postgres_fastapi_workflows.py`) are verified in the GitHub Actions `postgres-integration` job.
