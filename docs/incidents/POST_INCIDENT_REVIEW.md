# Post-Incident Reviews (PIR)

Every incident supports a structured Post-Incident Review (`post_incident_reviews`) with explicit review and publication gates.

## Workflow

1. `draft` — Authored via `PUT /api/v1/internal/incidents/{incident_id}/postmortem` (`support.incidents.manage`).
2. `in_review` — Submitted via `POST .../postmortem/submit`.
3. `approved` / `rejected` — Reviewed via `POST .../postmortem/review` (`support.postmortems.review`). Rejected drafts return to `draft` when edited.
4. `published` — Published via `POST .../postmortem/publish` (`support.postmortems.publish`). Only `approved` PIRs may be published.

## Corrective Action Items

- Tracked in `post_incident_action_items` with status (`open`, `in_progress`, `completed`, `cancelled`), optional owner, and target date.
