# ADR-014: Knowledge Version Immutability and Runbook Execution Safety

- **Status:** Accepted
- **Date:** 2026-12-05
- **Milestone:** M10 — Knowledge Base & Runbook Management

## Context

Support teams need reusable documentation and operational checklists without risking silent edits to published guidance, accidental exposure of internal notes/secrets to customers, or unsafe arbitrary command execution in runbooks.

## Decision

1. **Relational Immutable Revisions:** Both `knowledge_articles` and `runbooks` separate stable identity (`reference`) from `*_revisions` rows. Published revisions are marked `is_immutable=true`; editing published content creates a new `draft` revision (`version_number + 1`).
2. **Independent Review & Confirmation Gate:** Authors cannot self-approve their own revisions (`403`). Publishing `customer_visible` articles requires `support.knowledge.publish` and `confirm_customer_visible=true`.
3. **Structured, Non-Executing Runbooks:** `runbook_steps` only store structured `RunbookStepType` instructions and optional allowlisted `diagnostic_capability_id` references—never arbitrary shell/script fields. Execution sessions pin `runbook_revision_id` at start and distinguish `user_confirmed` from `system_verified`.

## Consequences

- Historical article revisions and active runbook execution sessions remain reproducible and auditable.
- Ticket-to-article drafting applies `redact_sensitive_text` and leaves new articles in `draft`.
