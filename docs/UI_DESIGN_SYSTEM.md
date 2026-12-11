# NextTrace UI Design System (M16)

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
- **Success (`emerald`):** Active grants, `ok` dependencies, met SLA targets.
- **Warning (`amber`):** Approaching SLA deadlines, suspended entities, `in_progress` states.
- **Danger (`rose`):** Breached SLAs, `SEV1`/`urgent` items, destructive actions (`Revoke`).
- **Neutral (`zinc`):** Default metadata, `closed` states, and secondary actions.

## 3. Shared Component Primitives (`apps/web/src/components/ui/`)
- **`Button` / `ButtonLink`:** Neutral `primary` (`zinc-900` / `zinc-100`), `secondary`, `ghost`, `destructive`, `destructive-outline`.
- **`PageHeader`:** Breadcrumbs, metadata badges, title, supporting description, and right-aligned actions.
- **`Table`:** Standardized `TableContainer`, `tableHeadClassName`, `tableHeaderCellClassName`, `tableRowClassName`.
- **`FormControls`:** `FormField`, `inputClassName`, `selectClassName`, `textareaClassName`.
- **`ConfirmDialog`:** Accessible modal confirmation for sensitive/destructive actions (no browser `alert()`/`confirm()`).
- **`StatePanel` / `ErrorAlert` / `EmptyState` / `RouteErrorFallback`:** Consistent loading, empty, and non-leaking error recovery states.
