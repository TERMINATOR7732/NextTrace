# SLA & Escalation Architecture (M08)

## Overview

NextTrace tracks response and resolution SLAs per ticket inside `apps/api` using organization-scoped policies, IANA-timezone business calendars, independent first-response and resolution clocks, append-only SLA audit history, and idempotent escalations.

## Domain Entities

- `business_calendars`: Organization-scoped IANA timezones, working weekdays, multiple daily intervals, holidays, and exceptional working days.
- `escalation_policies` & `escalation_levels`: Ordered escalation rules (`assigned_pse`, `support_manager`, `org_support_lead`) with signed minute offsets relative to first-response or resolution deadlines.
- `sla_policies`: Versioned organization policies matching ticket priority and optional category, with `use_business_hours`, `pause_on_waiting_on_customer`, and optional calendar/escalation references.
- `ticket_sla_instances`: Persisted per-ticket SLA state storing an immutable `policy_snapshot_json`, independent `first_response_status` and `resolution_status`, pause state, and accumulated pause duration.
- `ticket_sla_events`: Append-only SLA lifecycle and escalation audit trail.
- `ticket_escalations`: Idempotent escalation records guarded by `UNIQUE (ticket_sla_instance_id, escalation_level_id)`.

## Tenant Isolation

All 7 M08 tables include `organization_id` and enforce PostgreSQL `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY` bound to `app.current_organization_id`. Customer endpoints never expose SLA deadlines, policy configurations, or escalations.
