# Problem Management

NextTrace **Problems** (`PRB-YYYYMMDD-XXXXXX`) track underlying causes or recurring operational patterns across one or more incidents and tickets.

## Lifecycle

- `new` -> `investigating` -> `root_cause_identified` -> `known_error` -> `fix_in_progress` -> `resolved` -> `closed`
- Reopening from `resolved` or `closed` requires a `justification`.

## Suspected vs. Confirmed Root Cause

- `suspected_root_cause` captures unconfirmed hypotheses during investigation.
- `confirmed_root_cause` records verified root cause (`root_cause_confirmed_at` and `root_cause_confirmed_by_user_id` audited).
- Transitioning to `root_cause_identified` is blocked unless `confirmed_root_cause` is recorded.

## Associations

- `problem_incident_links`: Connects related incidents to a shared underlying problem.
- `problem_ticket_links` & `problem_evidence_links`: Tenant-scoped links enforced by active support grants and PostgreSQL RLS.
