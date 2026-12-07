# Notification Event Catalog (M12)

## Customer Events (`audience = customer`)

| Event Type | Category | Recipients | Trigger |
| --- | --- | --- | --- |
| `ticket.created` | `ticket_updates` | Active `CUSTOMER` members in `organization_id` | Customer creates ticket |
| `ticket.reply_received` | `ticket_updates` | Active `CUSTOMER` members in `organization_id` | Internal engineer posts `customer_reply` |
| `ticket.status_changed` | `ticket_updates` (non-essential) | Active `CUSTOMER` members in `organization_id` | Status transitions (other than resolved/closed/waiting) |
| `ticket.engineer_assigned` | `ticket_updates` (non-essential) | Active `CUSTOMER` members in `organization_id` | Active internal engineer assigned (exposes display name only) |
| `ticket.resolved` | `ticket_updates` | Active `CUSTOMER` members in `organization_id` | Ticket marked `resolved` |
| `ticket.closed` | `ticket_updates` (non-essential) | Active `CUSTOMER` members in `organization_id` | Ticket marked `closed` |
| `ticket.customer_action_requested` | `ticket_updates` | Active `CUSTOMER` members in `organization_id` | Ticket transitions to `waiting_on_customer` |
| `incident.customer_announcement` | `incident_updates` | Active `CUSTOMER` members of target linked orgs | Customer-visible update published during `declared`/`investigating` |
| `incident.customer_update` | `incident_updates` | Active `CUSTOMER` members of target linked orgs | Customer-visible incident update published |

## Internal Events (`audience = internal`)

| Event Type | Category | Recipients | Trigger |
| --- | --- | --- | --- |
| `internal.ticket_assigned` | `ticket_updates` | Assigned active internal engineer | Ticket assigned or reassigned |
| `internal.ticket_unassigned_created` | `ticket_updates` | Active internal users with valid org grant | New customer ticket created |
| `internal.ticket_customer_reply` | `ticket_updates` | Assigned/authorized internal engineer | Customer-visible ticket update |
| `internal.sla_approaching_breach` | `sla_escalations` | Assigned engineer or org-granted internal staff | SLA enters `notification_sla_warning_minutes` window |
| `internal.sla_breached` | `sla_escalations` | Assigned engineer or org-granted internal staff | First-response or resolution SLA breached |
| `internal.escalation_created` | `sla_escalations` | Escalation target user or org-granted internal staff | Escalation level triggered |
| `internal.escalation_updated` | `sla_escalations` (non-essential) | Escalation target user or org-granted internal staff | Escalation acknowledged or resolved |
| `internal.incident_created` | `incident_updates` | Org-granted internal staff (or Support Managers/Admins) | Incident created |
| `internal.incident_severity_changed` | `incident_updates` | Org-granted internal staff (or Support Managers/Admins) | Incident severity changed |
| `internal.incident_action_required` | `incident_updates` | Org-granted internal staff | Operational update requiring action |
| `internal.knowledge_review_assigned` | `knowledge_reviews` (non-essential) | Active `SUPPORT_MANAGER` / `PLATFORM_ADMIN` (excl. submitter) | Article revision submitted for review |
| `internal.runbook_review_assigned` | `knowledge_reviews` (non-essential) | Active `SUPPORT_MANAGER` / `PLATFORM_ADMIN` (excl. submitter) | Runbook revision submitted for review |

## Mandatory Security Events

- `security.alert` (`category = security_alerts`, `is_mandatory = True`): Cannot be disabled via user preferences.

## Channel Defaults

- **In-app**: Enabled by default (`in_app_enabled = True`).
- **Email**: Disabled by default (`email_enabled = False`, global `notification_email_enabled = False`, `notification_email_provider = "disabled"`).
