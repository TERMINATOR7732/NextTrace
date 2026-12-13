# NextTrace M16.1 Live UI Verification Captures

All screenshots in this directory were captured interactively in Playwright Chromium against the real running NextTrace stack (FastAPI `http://127.0.0.1:8000`, Vite `http://127.0.0.1:5173`, PostgreSQL 16 with `NOBYPASSRLS`) using synthetic seeded demo data and zero API mocks. No credentials or tokens appear in any capture.

## Capture Index

### Customer Portal (`customer/`)
- `01-login-desktop.png` — Unauthenticated `/login` screen (1440×900)
- `02-customer-dashboard.png` — Customer User `/portal` ticket queue with search & status controls
- `03-customer-create-ticket.png` — `/portal/tickets/new` ticket & attachment form
- `04-customer-ticket-detail.png` — `/portal/tickets/:id` after customer ticket + `.log` upload creation
- `04b-customer-ticket-with-reply.png` — Customer ticket detail showing PSE's customer-visible reply and attachment with internal note and evidence hidden
- `05-customer-incidents.png` — `/portal/incidents` service incident updates view
- `06-customer-knowledge.png` — `/portal/knowledge` published knowledge base reader
- `07-customer-notifications.png` — `/notifications` customer inbox view

### Internal PSE Workspace (`internal/`)
- `01-pse-workbench.png` — PSE `/internal` engineering workbench landing view
- `02-pse-ticket-queue.png` — `/internal/tickets` triage queue
- `03-pse-ticket-workspace.png` — `/internal/tickets/:id` showing workflow controls, timeline, internal note, customer reply, diagnostics & SLA
- `04-pse-incidents.png` — `/internal/incidents` list view
- `04b-pse-incident-detail.png` — `/internal/incidents/:id` detail view
- `05-pse-problems.png` — `/internal/problems` root-cause & known-error view
- `06-pse-sla-management.png` — Support Manager `/internal/sla` view for Acme Corporation
- `07-pse-diagnostic-agents.png` — `/internal/agents` enrolled diagnostic devices view
- `08-pse-knowledge-base.png` — `/internal/knowledge` internal knowledge repository
- `08b-pse-article-detail.png` — `/internal/knowledge/:id` revision & review detail view
- `09-pse-runbooks.png` — `/internal/runbooks` operational runbooks view
- `10-internal-notifications.png` — `/notifications` accessible to internal staff without customer-only gating

### Platform Administration (`administration/`)
- `00-platform-overview.png` — Unauthenticated `/` platform overview (`NextTrace Support Operations Platform`)
- `01-admin-overview-desktop.png` — Platform Admin `/internal/admin` post-login landing page
- `02-admin-organizations.png` — `/internal/admin/organizations` with live organization creation & inspection drawer
- `03-admin-users-inspect.png` — `/internal/admin/users` with `Inspect` detail panel open
- `04-admin-support-grants.png` — `/internal/admin/support-grants` grant management view
- `05-operations-health.png` — `/internal/operations` dependency, queue & configuration posture view
- `06-admin-forbidden-workbench.png` — Platform Admin accessing `/internal` cleanly gated with `Return to Assigned Workspace` recovery action

### Dark Mode (`dark-mode/`)
- `01-login-dark.png` — `/login` with validation feedback + Correlation ID
- `02-customer-dashboard-dark.png` — Customer Portal `/portal` dark surface verification
- `03-pse-ticket-workspace-dark.png` — PSE Ticket Workspace dark mode (internal note vs customer reply contrast, SLA, evidence, KB suggestions)
- `04-pse-incidents-dark.png` — Incidents table dark mode row hover/surface fix
- `05-admin-overview-dark.png` — Platform Administration dark mode

### Responsive (`responsive/`)
- `01-admin-overview-laptop-1280x800.png` — Platform Admin at `1280×800`
- `02-customer-dashboard-tablet-768x1024.png` — Customer Portal at `768×1024`
- `03-customer-dashboard-mobile-390x844.png` — Customer Portal at `390×844`
- `04-pse-workspace-mobile-390x844.png` — PSE Ticket Workspace at `390×844`
- `05-admin-overview-mobile-360x800.png` — Platform Admin at `360×800`
