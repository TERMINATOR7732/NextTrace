# Article Lifecycle & Versioning

## States

1. `draft` — Initial or newly branched revision under authoring.
2. `in_review` — Submitted for independent review (`POST .../submit`).
3. `approved` — Approved by an independent reviewer (`support.knowledge.review`). Authors are blocked from self-approving (`403`).
4. `published` — Live revision (`support.knowledge.publish`). Publishing `customer_visible` articles requires `confirm_customer_visible=true`.
5. `superseded` — Prior published revision replaced by a newer published revision, or an article explicitly superseded by another article.
6. `archived` — Retired from active discovery (`POST .../archive`).

## Version Immutability

- Published revisions are marked `is_immutable=true` and are never overwritten in place.
- Editing a published article automatically creates a new `draft` revision (`version_number + 1`) while preserving the prior published revision for readers and audit history.
