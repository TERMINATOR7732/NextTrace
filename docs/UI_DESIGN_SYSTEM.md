# NextTrace UI Design System (M16.1)

NextTrace uses a restrained, high-contrast neutral enterprise design system inspired by Linear, Datadog, and Stripe, avoiding excessive blue surfaces, neon accents, and decorative gradients.

## 1. Design Tokens (`apps/web/src/styles/tokens.css`)

| Token | Light Mode | Dark Mode | Purpose |
|---|---|---|---|
| `--nt-bg-canvas` | `#fafafa` | `#09090b` | Application canvas background |
| `--nt-bg-surface` | `#ffffff` | `#111113` | Primary content & panel surface |
| `--nt-bg-subtle` | `#f4f4f5` | `#18181b` | Secondary & hover surfaces |
| `--nt-border-hairline` | `#e4e4e7` | `#27272a` | Structural borders & dividers |
| `--nt-border-strong` | `#d4d4d8` | `#3f3f46` | Form inputs & interactive borders |
| `--nt-text-primary` | `#09090b` | `#f4f4f5` | Headings & primary body copy |
| `--nt-text-secondary` | `#3f3f46` | `#d4d4d8` | Supporting labels & table cells |
| `--nt-text-muted` | `#71717a` | `#a1a1aa` | Metadata & timestamps |
| `--nt-accent-ink` | `#18181b` | `#f4f4f5` | Primary action fill |
| `--nt-accent-fg` | `#fafafa` | `#09090b` | Primary action text |
| `--nt-focus-ring` | `#52525b` | `#a1a1aa` | Accessible keyboard focus ring |

## 2. Semantic Status Colors
- **Success (`emerald`):** Active grants, `ok` dependencies, met SLA targets, published knowledge articles, customer-visible reply indicator.
- **Warning (`amber`):** Approaching SLA deadlines, suspended entities, `in_progress` states, and Internal-Only staff notes/evidence isolation warnings.
- **Danger (`rose`):** Breached SLAs, `SEV1`/`urgent` items, destructive actions (`Revoke`), and non-leaking error alerts.
- **Neutral (`zinc`):** Default metadata, `new`/`open`/`closed` states, unread notification highlights (`zinc-100` / `zinc-800`), `SEV3`/`Shared` tags, and secondary/ghost actions.

## 3. Shared Component Primitives (`apps/web/src/components/ui/`)
- **`Button` / `ButtonLink`:** Neutral `primary` (`zinc-900` / `zinc-100`), `secondary`, `ghost`, `destructive`, `destructive-outline`.
- **`PageHeader`:** Breadcrumbs, metadata badges, title, supporting description, and right-aligned actions.
- **`Table`:** Standardized `TableContainer`, `tableHeadClassName`, `tableHeaderCellClassName`, `tableRowClassName`. Interactive inspection rows (organizations, users) highlight consistently on hover.
- **`FormControls`:** `FormField`, `inputClassName`, `selectClassName`, `textareaClassName`.
- **`ConfirmDialog`:** Accessible modal confirmation for sensitive/destructive actions (no browser `alert()`/`confirm()`).
- **`StatePanel` / `ErrorAlert` / `EmptyState` / `RouteErrorFallback`:** Consistent loading, empty, and non-leaking error recovery states across customer, internal, and administration shells.

## 4. Role-Aware Navigation & Visibility Rules
- Post-login landing routes derive from `resolveDefaultRouteForUser`: Customer (`customer_*`) -> `/portal`; PSE / Support Manager (`support.tickets.read`) -> `/internal`; Platform Admin (`platform_admin`) -> `/internal/admin`.
- Notification routes (`/notifications`, `/notifications/preferences`) sit inside `AuthenticatedRoute` so both customer and internal users have access from the header notification popover.
- Route guards (`InternalRoute`, `ProtectedRoute`, `PlatformAdminRoute`) render accessible alerts with one-click recovery back to the user's authorized workspace.
- Verified across `1440×900`, `1280×800`, `768×1024`, `390×844`, and `360×800` in Light and Dark themes with zero horizontal overflow (`scrollWidth <= innerWidth`).
