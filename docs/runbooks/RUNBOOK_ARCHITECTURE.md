# Runbook Architecture

NextTrace **Runbooks** (`RBK-YYYYMMDD-XXXXXX`) are controlled, internal-only operational checklists—never arbitrary shell, PowerShell, Python, or SQL execution engines.

## Structured Step Types

- `instruction`: Ordered procedural guidance.
- `check`: Verification check before proceeding.
- `decision`: Branching operational decision point.
- `validation`: Explicit validation step with expected result.
- `warning`: Safety or blast-radius warning.
- `approval_required`: Explicit human approval checkpoint.
- `manual_action`: Controlled manual operator action.

Steps may optionally reference an allowlisted `diagnostic_capability_id` to point engineers to the separately authorized diagnostic workflow, without ever executing commands from the runbook itself.

## Versioning & Review

Runbooks follow the same immutable revision model (`draft` → `in_review` → `approved` → `published` / `archived` / `superseded`) with independent reviewer enforcement (`support.runbooks.review`).
