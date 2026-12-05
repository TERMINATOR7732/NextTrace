# Knowledge Search & Visibility Boundaries

## Visibility Classifications

- **`internal_only`**: Accessible only to internal users with `support.knowledge.read`.
- **`organization_restricted`**: Requires `organization_id` and active `OrganizationSupportGrant` access for internal engineers; enforced by PostgreSQL `ENABLE` + `FORCE ROW LEVEL SECURITY`.
- **`customer_visible`**: Accessible to customers only after independent approval and explicit `confirm_customer_visible=true` publication.

## Customer Isolation

Customer endpoints (`/api/v1/organizations/{organization_id}/knowledge/articles`) strictly filter for `visibility = 'customer_visible'`, `is_archived = false`, and `status = 'published'`. Drafts, internal-only articles, organization-restricted articles, internal review notes, and runbooks are never exposed.

## Deterministic Search & Workspace Suggestions

- Search ranks matches across `reference`, `title`, `tags`, `category`, `product_service`, `summary`, and `body` after authorization/visibility filtering.
- Ticket workspace suggestions (`GET /api/v1/internal/tickets/{ticket_id}/knowledge`) use deterministic product, category, tag, and keyword matching and are explicitly marked `is_recommendation_only=true`.
- Local SQLite test runs exercise the Python scoring/filtering path; PostgreSQL full-text indexes and live RLS policies require a PostgreSQL instance.
