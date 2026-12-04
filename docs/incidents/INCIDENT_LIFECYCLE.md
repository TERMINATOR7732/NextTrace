# Incident Lifecycle

## States

1. `detected` — Initial declaration (`SEV1`–`SEV4`).
2. `investigating` — Active triage and root-cause isolation.
3. `identified` — Cause or trigger identified.
4. `mitigating` — Mitigation in progress (`mitigated_at` recorded).
5. `monitoring` — Fix applied; stability being verified.
6. `resolved` — Service restored (`resolved_at` recorded; linked tickets remain independent).
7. `closed` — Administrative closure (`closed_at` recorded).

## Reopening Rules

- Transitioning from `resolved` or `closed` back to `investigating` requires a non-empty `justification` (>= 3 characters).
- Reopening clears `resolved_at` and `closed_at` and appends an immutable `IncidentTimelineEvent`.

## Severity Changes

- Severity changes (`SEV1`–`SEV4`) require a `reason` and append a `severity_changed` timeline event.
