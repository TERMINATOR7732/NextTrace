# Runbook Execution Sessions

## Fixed-Version Snapshot

Starting a session (`POST /api/v1/internal/runbooks/{runbook_id}/sessions`) pins `runbook_revision_id` to the current published revision and materializes `runbook_step_executions` for that snapshot. Later edits to the runbook create a new draft revision and never alter active or historical execution sessions.

## Step Semantics & Validation Source

- **Mandatory vs. Optional Steps:** Mandatory steps (`is_mandatory=true`) cannot be skipped (`400`). Optional steps may be skipped only with a non-empty `reason`.
- **User Confirmation vs. System Verification:** Step completion records `validation_source='user_confirmed'` and `user_confirmed_at`. Validation records distinguish `user_confirmed` from `system_verified`.
- **Session Completion & Cancellation:** Completing a session requires all mandatory steps to be `completed` or `validated`. Cancelling an in-progress session requires a `cancellation_reason`.
