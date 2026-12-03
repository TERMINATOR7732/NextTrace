# ADR-006: Role Scope Separation and Membership Role Assignment Strategy

- **Status:** Approved
- **Date:** 2026-12-03
- **Milestone:** M01.1

## 1. Context

NextTrace has two distinct user populations: internal support staff (`Platform Admin`, `Support Manager`, `Product Support Engineer`) and external customer users (`Customer Admin`, `Customer User`). Internal roles operate globally across authorized support queues, whereas customer roles must be strictly bounded to a specific customer organization.

## 2. Decision

**Approved decision:**
1. Separate roles by explicit `scope` (`global_internal` vs. `organization`) in the `roles` catalog.
2. Assign `global_internal` roles exclusively through `user_global_roles` (only for `internal` accounts).
3. Assign `organization` roles exclusively through a required `role_id` foreign key on `organization_memberships` (one active primary customer role per membership, only for `customer` accounts).

## 3. Alternatives Considered

1. **Single Unified `user_roles` Table with Nullable `organization_id`:** Rejected because nullable unique constraints in SQL allow subtle duplicate global rows and make it easier to accidentally assign an internal role with a tenant ID or a customer role without one.
2. **Many-to-Many `membership_roles` Join Table from Day One:** Rejected for M01.1 as premature complexity; `Customer Admin` and `Customer User` are mutually exclusive primary roles per organization membership.

## 4. Consequences

- **Positive:** Structural separation between internal global privileges and customer tenant memberships; unambiguous primary role per membership; clean, indexed queries for both populations.
- **Negative:** If a future customer tier requires additive custom roles per membership, a `membership_roles` join table can be introduced in a future migration without altering `user_global_roles`.

## 5. Unresolved Considerations (Requires Evaluation in M01.2+)

- **Fine-Grained Internal Queue Scoping:** Evaluate in M02+ whether `Product Support Engineer` or `Support Manager` needs optional team/product-line scoping on top of global internal roles.
