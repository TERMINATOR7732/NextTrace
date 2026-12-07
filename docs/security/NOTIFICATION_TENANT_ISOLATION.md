# Notification Tenant Isolation & Security Boundaries (M12)

## Strict Audience & Tenant Separation

1. **Customer vs. Internal Isolation**:
   - Customer notifications (`audience = customer`) only cover customer-visible ticket events and published customer-visible incident updates for organizations where the user holds an `ACTIVE` membership.
   - Internal notes, investigation evidence, diagnostic job logs, internal SLA breaches/escalations, and internal incident updates never emit customer outbox records.
   - Inbox queries filter by both `recipient_user_id == auth.user.id` and `audience == expected_audience(auth.user)`.
2. **Re-Verification on Delivery & Open**:
   - Before delivering an outbox item, `verify_recipient_eligibility` checks that the recipient user is `ACTIVE` and still holds an active org membership (for customers) or active `OrganizationSupportGrant` / `PLATFORM_ADMIN` role (for internal staff). If eligibility was revoked, the outbox item is `cancelled`.
   - When listing or marking a notification as read, the service re-verifies recipient authorization and returns `404 Not Found` for non-existent, cross-user, or unauthorized notifications.
3. **Preference Boundaries**:
   - Customers cannot configure internal-only categories (`sla_escalations`, `knowledge_reviews`; rejected with `422`).
   - `security_alerts` cannot be disabled (`422`).
   - All preference changes are recorded in `notification_preference_audit_events`.
4. **PostgreSQL Row-Level Security (RLS)**:
   - Migration `20261207_0015_m12_notifications.py` enables `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` on all 5 M12 tables (`notifications`, `notification_outbox`, `notification_delivery_attempts`, `notification_preferences`, `notification_preference_audit_events`).
