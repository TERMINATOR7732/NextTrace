# ADR-013: Incident Tenancy and Shared Multi-Organization Disclosure

- **Status:** Accepted
- **Date:** 2026-12-04
- **Milestone:** M09 — Incident & Problem Management

## Context

Operational incidents can affect a single organization or multiple customer organizations simultaneously. Customer organizations must receive timely status announcements without ever discovering whether other organizations were affected or seeing internal engineering notes.

## Decision

1. **Dual-boundary model:** `incidents`, `incident_timeline_events`, `problems`, `problem_incident_links`, `problem_timeline_events`, `post_incident_reviews`, and `post_incident_action_items` are internal operational tables. All organization-linked tables (`incident_organizations`, `incident_ticket_links`, `incident_evidence_links`, `incident_customer_updates`, `problem_ticket_links`, `problem_evidence_links`) carry `organization_id` with PostgreSQL `ENABLE` + `FORCE ROW LEVEL SECURITY`.
2. **Per-organization customer announcements:** Publishing a customer update writes one `incident_customer_updates` row per authorized target organization, gated by `support.incidents.publish` and `confirm_customer_visible=true`.
3. **Scoped internal visibility:** Internal endpoints filter associated organizations, linked tickets, evidence, and customer updates to the caller's active `OrganizationSupportGrant` set.

## Consequences

- Zero cross-tenant inference on shared incidents for both customers and partially-scoped internal engineers.
- Resolving an incident never mutates ticket status or SLA clocks.
