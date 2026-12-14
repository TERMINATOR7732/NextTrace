# NextTrace API Inventory

Total registered OpenAPI endpoints: **138**

| Method | Route | Domain Tag | Request Schema | Response Codes | Summary |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/api/v1/agent/enroll` | Diagnostic Agent Protocol | `AgentEnrollRequest` | 201, 422, 429 | Exchange a single-use pairing code for a device credential |
| `POST` | `/api/v1/agent/heartbeat` | Diagnostic Agent Protocol | `AgentHeartbeatRequest` | 200, 422 | Report agent health, version, and declared capabilities |
| `GET` | `/api/v1/agent/jobs/next` | Diagnostic Agent Protocol | `-` | 200 | Poll for the next authorized diagnostic job |
| `POST` | `/api/v1/agent/jobs/{job_id}/claim` | Diagnostic Agent Protocol | `-` | 200, 422 | Atomically claim a queued diagnostic job |
| `POST` | `/api/v1/agent/jobs/{job_id}/result` | Diagnostic Agent Protocol | `AgentJobResultSubmitRequest` | 200, 422 | Submit terminal diagnostic job outcome and sanitized output |
| `POST` | `/api/v1/agent/jobs/{job_id}/status` | Diagnostic Agent Protocol | `AgentJobStatusUpdateRequest` | 200, 422 | Report agent job validation/running progress |
| `POST` | `/api/v1/agent/rotate-credential` | Diagnostic Agent Protocol | `-` | 200 | Rotate the authenticated diagnostic agent's Bearer credential |
| `GET` | `/api/v1/auth/csrf` | Authentication | `-` | 200 | Obtain session-bound CSRF token |
| `POST` | `/api/v1/auth/login` | Authentication | `LoginRequest` | 200, 422 | Authenticate user and issue server-managed session cookie |
| `POST` | `/api/v1/auth/logout` | Authentication | `-` | 200 | Revoke current session and clear cookie |
| `GET` | `/api/v1/auth/me` | Authentication | `-` | 200 | Get current authenticated user |
| `GET` | `/api/v1/health` | System | `-` | 200 | Process liveness check |
| `GET` | `/api/v1/internal/agents` | Internal Diagnostic Agents | `-` | 200 | List enrolled internal diagnostic agent devices |
| `GET` | `/api/v1/internal/agents/enrollment-codes` | Internal Diagnostic Agents | `-` | 200, 422 | List recent diagnostic agent pairing codes and their non-secret status |
| `POST` | `/api/v1/internal/agents/enrollment-codes` | Internal Diagnostic Agents | `AgentEnrollmentCodeCreateRequest` | 201, 422, 429 | Generate a single-use, short-lived diagnostic agent pairing code |
| `POST` | `/api/v1/internal/agents/enrollment-codes/{code_id}/revoke` | Internal Diagnostic Agents | `-` | 200, 409, 422 | Revoke an unused diagnostic agent pairing code |
| `GET` | `/api/v1/internal/agents/installer/download` | Internal Diagnostic Agents | `-` | 200, 404 | Download verified Windows diagnostic agent installer when configured |
| `GET` | `/api/v1/internal/agents/installer/metadata` | Internal Diagnostic Agents | `-` | 200 | Inspect optional verified Windows diagnostic agent installer availability and checksum |
| `GET` | `/api/v1/internal/agents/{device_id}` | Internal Diagnostic Agents | `-` | 200, 422 | Get a single enrolled diagnostic agent device |
| `POST` | `/api/v1/internal/agents/{device_id}/revoke` | Internal Diagnostic Agents | `-` | 200, 422 | Immediately revoke an enrolled diagnostic agent device |
| `GET` | `/api/v1/internal/assignees` | Internal Support Tickets | `-` | 200 | List active internal support personnel eligible for ticket assignment |
| `GET` | `/api/v1/internal/diagnostic-jobs/{job_id}` | Internal Diagnostics | `-` | 200, 422 | Inspect a single diagnostic job and its sanitized result |
| `POST` | `/api/v1/internal/diagnostic-jobs/{job_id}/cancel` | Internal Diagnostics | `-` | 200, 422 | Cancel a queued or running diagnostic job |
| `GET` | `/api/v1/internal/diagnostics/capabilities` | Internal Diagnostics | `-` | 200 | List server-registered M07 diagnostic capabilities |
| `GET` | `/api/v1/internal/escalations` | Internal SLA & Escalations | `-` | 200, 422 | Get Escalations |
| `POST` | `/api/v1/internal/escalations/{escalation_id}/acknowledge` | Internal SLA & Escalations | `-` | 200, 422 | Post Acknowledge Escalation |
| `POST` | `/api/v1/internal/escalations/{escalation_id}/resolve` | Internal SLA & Escalations | `-` | 200, 422 | Post Resolve Escalation |
| `GET` | `/api/v1/internal/incidents` | Internal Incidents & Problems | `-` | 200, 422 | Get Internal Incidents |
| `POST` | `/api/v1/internal/incidents` | Internal Incidents & Problems | `IncidentCreateRequest` | 201, 422 | Post Internal Incident |
| `GET` | `/api/v1/internal/incidents/{incident_id}` | Internal Incidents & Problems | `-` | 200, 422 | Get Internal Incident Detail |
| `PATCH` | `/api/v1/internal/incidents/{incident_id}` | Internal Incidents & Problems | `IncidentUpdateRequest` | 200, 422 | Patch Internal Incident |
| `POST` | `/api/v1/internal/incidents/{incident_id}/assign` | Internal Incidents & Problems | `IncidentAssignRequest` | 200, 422 | Post Internal Incident Assign |
| `POST` | `/api/v1/internal/incidents/{incident_id}/customer-updates` | Internal Incidents & Problems | `IncidentCustomerUpdatePublishRequest` | 201, 422 | Post Internal Incident Customer Update |
| `POST` | `/api/v1/internal/incidents/{incident_id}/evidence` | Internal Incidents & Problems | `IncidentEvidenceLinkRequest` | 200, 422 | Post Internal Incident Evidence Link |
| `POST` | `/api/v1/internal/incidents/{incident_id}/notes` | Internal Incidents & Problems | `IncidentNoteCreateRequest` | 200, 422 | Post Internal Incident Note |
| `POST` | `/api/v1/internal/incidents/{incident_id}/organizations` | Internal Incidents & Problems | `IncidentOrganizationAddRequest` | 200, 422 | Post Internal Incident Organization |
| `PUT` | `/api/v1/internal/incidents/{incident_id}/postmortem` | Internal Incidents & Problems | `PostIncidentReviewUpsertRequest` | 200, 422 | Put Internal Incident Pir |
| `POST` | `/api/v1/internal/incidents/{incident_id}/postmortem/actions` | Internal Incidents & Problems | `PostIncidentActionCreateRequest` | 201, 422 | Post Internal Incident Pir Action |
| `PATCH` | `/api/v1/internal/incidents/{incident_id}/postmortem/actions/{action_id}` | Internal Incidents & Problems | `PostIncidentActionUpdateRequest` | 200, 422 | Patch Internal Incident Pir Action |
| `POST` | `/api/v1/internal/incidents/{incident_id}/postmortem/publish` | Internal Incidents & Problems | `-` | 200, 422 | Post Internal Incident Pir Publish |
| `POST` | `/api/v1/internal/incidents/{incident_id}/postmortem/review` | Internal Incidents & Problems | `PostIncidentReviewDecisionRequest` | 200, 422 | Post Internal Incident Pir Review |
| `POST` | `/api/v1/internal/incidents/{incident_id}/postmortem/submit` | Internal Incidents & Problems | `-` | 200, 422 | Post Internal Incident Pir Submit |
| `POST` | `/api/v1/internal/incidents/{incident_id}/severity` | Internal Incidents & Problems | `IncidentSeverityChangeRequest` | 200, 422 | Post Internal Incident Severity |
| `POST` | `/api/v1/internal/incidents/{incident_id}/tickets` | Internal Incidents & Problems | `IncidentTicketLinkRequest` | 200, 422 | Post Internal Incident Ticket Link |
| `POST` | `/api/v1/internal/incidents/{incident_id}/tickets/{ticket_id}/unlink` | Internal Incidents & Problems | `IncidentTicketUnlinkRequest` | 200, 422 | Post Internal Incident Ticket Unlink |
| `POST` | `/api/v1/internal/incidents/{incident_id}/transition` | Internal Incidents & Problems | `IncidentTransitionRequest` | 200, 422 | Post Internal Incident Transition |
| `GET` | `/api/v1/internal/knowledge/articles` | Internal Knowledge & Runbooks | `-` | 200, 422 | Get Internal Articles |
| `POST` | `/api/v1/internal/knowledge/articles` | Internal Knowledge & Runbooks | `ArticleCreateRequest` | 201, 422 | Post Internal Article |
| `GET` | `/api/v1/internal/knowledge/articles/{article_id}` | Internal Knowledge & Runbooks | `-` | 200, 422 | Get Internal Article |
| `PATCH` | `/api/v1/internal/knowledge/articles/{article_id}` | Internal Knowledge & Runbooks | `ArticleDraftUpdateRequest` | 200, 422 | Patch Internal Article |
| `POST` | `/api/v1/internal/knowledge/articles/{article_id}/archive` | Internal Knowledge & Runbooks | `-` | 200, 422 | Post Internal Article Archive |
| `POST` | `/api/v1/internal/knowledge/articles/{article_id}/feedback` | Internal Knowledge & Runbooks | `ArticleFeedbackRequest` | 200, 422 | Post Internal Article Feedback |
| `POST` | `/api/v1/internal/knowledge/articles/{article_id}/links` | Internal Knowledge & Runbooks | `ArticleLinkRequest` | 200, 422 | Post Internal Article Link |
| `DELETE` | `/api/v1/internal/knowledge/articles/{article_id}/links/{target_type}/{target_id}` | Internal Knowledge & Runbooks | `-` | 200, 422 | Delete Internal Article Link |
| `POST` | `/api/v1/internal/knowledge/articles/{article_id}/publish` | Internal Knowledge & Runbooks | `ArticlePublishRequest` | 200, 422 | Post Internal Article Publish |
| `POST` | `/api/v1/internal/knowledge/articles/{article_id}/review` | Internal Knowledge & Runbooks | `ArticleReviewDecisionRequest` | 200, 422 | Post Internal Article Review |
| `POST` | `/api/v1/internal/knowledge/articles/{article_id}/submit` | Internal Knowledge & Runbooks | `-` | 200, 422 | Post Internal Article Submit |
| `POST` | `/api/v1/internal/knowledge/articles/{article_id}/supersede` | Internal Knowledge & Runbooks | `ArticleSupersedeRequest` | 200, 422 | Post Internal Article Supersede |
| `GET` | `/api/v1/internal/notifications/health` | Internal Notifications | `-` | 200 | Inspect notification outbox delivery health (internal admin/manager) |
| `GET` | `/api/v1/internal/organizations/{organization_id}/sla/calendars` | Internal SLA & Escalations | `-` | 200 | Get Org Calendars |
| `POST` | `/api/v1/internal/organizations/{organization_id}/sla/calendars` | Internal SLA & Escalations | `BusinessCalendarCreateRequest` | 201, 422 | Post Org Calendar |
| `PATCH` | `/api/v1/internal/organizations/{organization_id}/sla/calendars/{calendar_id}` | Internal SLA & Escalations | `BusinessCalendarUpdateRequest` | 200, 422 | Patch Org Calendar |
| `GET` | `/api/v1/internal/organizations/{organization_id}/sla/escalation-policies` | Internal SLA & Escalations | `-` | 200 | Get Org Escalation Policies |
| `POST` | `/api/v1/internal/organizations/{organization_id}/sla/escalation-policies` | Internal SLA & Escalations | `EscalationPolicyCreateRequest` | 201, 422 | Post Org Escalation Policy |
| `GET` | `/api/v1/internal/organizations/{organization_id}/sla/policies` | Internal SLA & Escalations | `-` | 200 | Get Org Sla Policies |
| `POST` | `/api/v1/internal/organizations/{organization_id}/sla/policies` | Internal SLA & Escalations | `SlaPolicyCreateRequest` | 201, 422 | Post Org Sla Policy |
| `PATCH` | `/api/v1/internal/organizations/{organization_id}/sla/policies/{policy_id}` | Internal SLA & Escalations | `SlaPolicyUpdateRequest` | 200, 422 | Patch Org Sla Policy |
| `GET` | `/api/v1/internal/organizations/{organization_id}/sla/summary` | Internal SLA & Escalations | `-` | 200 | Get Org Sla Summary |
| `GET` | `/api/v1/internal/problems` | Internal Incidents & Problems | `-` | 200, 422 | Get Internal Problems |
| `POST` | `/api/v1/internal/problems` | Internal Incidents & Problems | `ProblemCreateRequest` | 201, 422 | Post Internal Problem |
| `GET` | `/api/v1/internal/problems/{problem_id}` | Internal Incidents & Problems | `-` | 200, 422 | Get Internal Problem Detail |
| `PATCH` | `/api/v1/internal/problems/{problem_id}` | Internal Incidents & Problems | `ProblemUpdateRequest` | 200, 422 | Patch Internal Problem |
| `POST` | `/api/v1/internal/problems/{problem_id}/evidence` | Internal Incidents & Problems | `ProblemEvidenceLinkRequest` | 200, 422 | Post Internal Problem Evidence Link |
| `POST` | `/api/v1/internal/problems/{problem_id}/incidents` | Internal Incidents & Problems | `ProblemIncidentLinkRequest` | 200, 422 | Post Internal Problem Incident Link |
| `POST` | `/api/v1/internal/problems/{problem_id}/tickets` | Internal Incidents & Problems | `ProblemTicketLinkRequest` | 200, 422 | Post Internal Problem Ticket Link |
| `POST` | `/api/v1/internal/problems/{problem_id}/transition` | Internal Incidents & Problems | `ProblemTransitionRequest` | 200, 422 | Post Internal Problem Transition |
| `GET` | `/api/v1/internal/runbook-sessions/{session_id}` | Internal Knowledge & Runbooks | `-` | 200, 422 | Get Internal Runbook Session |
| `POST` | `/api/v1/internal/runbook-sessions/{session_id}/cancel` | Internal Knowledge & Runbooks | `RunbookSessionCancelRequest` | 200, 422 | Post Runbook Session Cancel |
| `POST` | `/api/v1/internal/runbook-sessions/{session_id}/complete` | Internal Knowledge & Runbooks | `RunbookSessionCompleteRequest` | 200, 422 | Post Runbook Session Complete |
| `POST` | `/api/v1/internal/runbook-sessions/{session_id}/steps/{step_order}/complete` | Internal Knowledge & Runbooks | `RunbookStepCompleteRequest` | 200, 422 | Post Runbook Step Complete |
| `POST` | `/api/v1/internal/runbook-sessions/{session_id}/steps/{step_order}/fail` | Internal Knowledge & Runbooks | `RunbookStepFailRequest` | 200, 422 | Post Runbook Step Fail |
| `POST` | `/api/v1/internal/runbook-sessions/{session_id}/steps/{step_order}/skip` | Internal Knowledge & Runbooks | `RunbookStepSkipRequest` | 200, 422 | Post Runbook Step Skip |
| `POST` | `/api/v1/internal/runbook-sessions/{session_id}/steps/{step_order}/validate` | Internal Knowledge & Runbooks | `RunbookStepValidateRequest` | 200, 422 | Post Runbook Step Validate |
| `GET` | `/api/v1/internal/runbooks` | Internal Knowledge & Runbooks | `-` | 200, 422 | Get Internal Runbooks |
| `POST` | `/api/v1/internal/runbooks` | Internal Knowledge & Runbooks | `RunbookCreateRequest` | 201, 422 | Post Internal Runbook |
| `GET` | `/api/v1/internal/runbooks/{runbook_id}` | Internal Knowledge & Runbooks | `-` | 200, 422 | Get Internal Runbook |
| `PATCH` | `/api/v1/internal/runbooks/{runbook_id}` | Internal Knowledge & Runbooks | `RunbookDraftUpdateRequest` | 200, 422 | Patch Internal Runbook |
| `POST` | `/api/v1/internal/runbooks/{runbook_id}/archive` | Internal Knowledge & Runbooks | `-` | 200, 422 | Post Internal Runbook Archive |
| `POST` | `/api/v1/internal/runbooks/{runbook_id}/links` | Internal Knowledge & Runbooks | `RunbookLinkRequest` | 200, 422 | Post Internal Runbook Link |
| `POST` | `/api/v1/internal/runbooks/{runbook_id}/publish` | Internal Knowledge & Runbooks | `-` | 200, 422 | Post Internal Runbook Publish |
| `POST` | `/api/v1/internal/runbooks/{runbook_id}/review` | Internal Knowledge & Runbooks | `ArticleReviewDecisionRequest` | 200, 422 | Post Internal Runbook Review |
| `GET` | `/api/v1/internal/runbooks/{runbook_id}/sessions` | Internal Knowledge & Runbooks | `-` | 200, 422 | Get Internal Runbook Sessions |
| `POST` | `/api/v1/internal/runbooks/{runbook_id}/sessions` | Internal Knowledge & Runbooks | `RunbookSessionStartRequest` | 201, 422 | Post Internal Runbook Session Start |
| `POST` | `/api/v1/internal/runbooks/{runbook_id}/submit` | Internal Knowledge & Runbooks | `-` | 200, 422 | Post Internal Runbook Submit |
| `POST` | `/api/v1/internal/sla/evaluate` | Internal SLA & Escalations | `-` | 200 | Post Evaluate Sla Batch |
| `GET` | `/api/v1/internal/tickets` | Internal Support Tickets | `-` | 200, 422 | List support tickets within the internal user's authorized support scope |
| `GET` | `/api/v1/internal/tickets/{ticket_id}` | Internal Support Tickets | `-` | 200, 422 | Get internal ticket workspace detail |
| `GET` | `/api/v1/internal/tickets/{ticket_id}/activity` | Internal Support Tickets | `-` | 200, 422 | Get authorized ticket activity timeline |
| `PATCH` | `/api/v1/internal/tickets/{ticket_id}/assignment` | Internal Support Tickets | `InternalTicketAssignmentRequest` | 200, 422 | Assign or unassign an active internal support engineer |
| `GET` | `/api/v1/internal/tickets/{ticket_id}/attachments` | Internal Evidence Attachments | `-` | 200, 422 | List customer-visible attachments on an authorized internal ticket |
| `DELETE` | `/api/v1/internal/tickets/{ticket_id}/attachments/{attachment_id}` | Internal Evidence Attachments | `-` | 200, 422 | Disable/delete an authorized internal attachment |
| `GET` | `/api/v1/internal/tickets/{ticket_id}/attachments/{attachment_id}` | Internal Evidence Attachments | `-` | 200, 422 | Retrieve metadata for an authorized internal or ticket attachment |
| `GET` | `/api/v1/internal/tickets/{ticket_id}/attachments/{attachment_id}/download` | Internal Evidence Attachments | `-` | 200, 422 | Download an authorized internal or ticket attachment |
| `GET` | `/api/v1/internal/tickets/{ticket_id}/diagnostic-jobs` | Internal Diagnostics | `-` | 200, 422 | List diagnostic jobs for an authorized internal ticket |
| `POST` | `/api/v1/internal/tickets/{ticket_id}/diagnostic-jobs` | Internal Diagnostics | `DiagnosticJobCreateRequest` | 201, 422 | Queue a sandboxed diagnostic job for a ticket on an enrolled agent |
| `GET` | `/api/v1/internal/tickets/{ticket_id}/evidence` | Internal Support Tickets | `-` | 200, 422 | List internal investigation evidence for an authorized ticket |
| `POST` | `/api/v1/internal/tickets/{ticket_id}/evidence` | Internal Support Tickets | `EvidenceCreateRequest` | 201, 422 | Record internal investigation evidence for an authorized ticket |
| `GET` | `/api/v1/internal/tickets/{ticket_id}/evidence/{evidence_id}` | Internal Support Tickets | `-` | 200, 422 | Get a single internal investigation evidence record |
| `PATCH` | `/api/v1/internal/tickets/{ticket_id}/evidence/{evidence_id}` | Internal Support Tickets | `EvidenceUpdateRequest` | 200, 422 | Update internal investigation evidence classification or content |
| `GET` | `/api/v1/internal/tickets/{ticket_id}/evidence/{evidence_id}/attachments` | Internal Evidence Attachments | `-` | 200, 422 | List internal attachments for an authorized investigation evidence record |
| `POST` | `/api/v1/internal/tickets/{ticket_id}/evidence/{evidence_id}/attachments` | Internal Evidence Attachments | `Body_post_internal_evidence_attachment_api_v1_internal_tickets__ticket_id__evidence__evidence_id__attachments_post` | 201, 422 | Upload an internal-only attachment to an authorized investigation evidence record |
| `GET` | `/api/v1/internal/tickets/{ticket_id}/knowledge` | Internal Knowledge & Runbooks | `-` | 200, 422 | Get Ticket Knowledge |
| `POST` | `/api/v1/internal/tickets/{ticket_id}/knowledge/draft-article` | Internal Knowledge & Runbooks | `ArticleDraftFromTicketRequest` | 201, 422 | Post Ticket Draft Article |
| `POST` | `/api/v1/internal/tickets/{ticket_id}/messages` | Internal Support Tickets | `InternalTicketMessageCreateRequest` | 201, 422 | Add an internal note or customer-visible reply to a ticket |
| `PATCH` | `/api/v1/internal/tickets/{ticket_id}/priority` | Internal Support Tickets | `InternalTicketPriorityRequest` | 200, 422 | Update internal ticket priority |
| `GET` | `/api/v1/internal/tickets/{ticket_id}/sla` | Internal SLA & Escalations | `-` | 200, 422 | Get Ticket Sla |
| `GET` | `/api/v1/internal/tickets/{ticket_id}/sla/events` | Internal SLA & Escalations | `-` | 200, 422 | Get Ticket Sla History |
| `POST` | `/api/v1/internal/tickets/{ticket_id}/sla/recalculate` | Internal SLA & Escalations | `-` | 200, 422 | Post Ticket Sla Recalculate |
| `PATCH` | `/api/v1/internal/tickets/{ticket_id}/status` | Internal Support Tickets | `InternalTicketStatusRequest` | 200, 422 | Transition ticket workflow status |
| `GET` | `/api/v1/internal/tickets/{ticket_id}/timeline` | Internal Support Tickets | `-` | 200, 422 | Get paginated chronological investigation and audit timeline |
| `GET` | `/api/v1/internal/workbench/summary` | Internal Support Tickets | `-` | 200 | Get server-computed PSE workbench queue counts |
| `GET` | `/api/v1/notifications` | Notifications | `-` | 200, 422 | List authenticated user notifications |
| `GET` | `/api/v1/notifications/preferences` | Notifications | `-` | 200 | Get notification preferences for the current user |
| `PUT` | `/api/v1/notifications/preferences` | Notifications | `NotificationPreferenceUpdateRequest` | 200, 422 | Update notification preferences for the current user |
| `POST` | `/api/v1/notifications/read-all` | Notifications | `-` | 200 | Mark all unread notifications as read |
| `GET` | `/api/v1/notifications/unread-count` | Notifications | `-` | 200 | Get unread notification count |
| `POST` | `/api/v1/notifications/{notification_id}/read` | Notifications | `-` | 200, 422 | Mark a notification as read |
| `GET` | `/api/v1/organizations/{organization_id}/incidents` | Customer Incidents | `-` | 200 | Get Customer Incident Updates |
| `GET` | `/api/v1/organizations/{organization_id}/knowledge/articles` | Customer Knowledge Base | `-` | 200, 422 | Get Customer Articles |
| `GET` | `/api/v1/organizations/{organization_id}/knowledge/articles/{article_id}` | Customer Knowledge Base | `-` | 200, 422 | Get Customer Article |
| `POST` | `/api/v1/organizations/{organization_id}/knowledge/articles/{article_id}/feedback` | Customer Knowledge Base | `ArticleFeedbackRequest` | 200, 422 | Post Customer Article Feedback |
| `GET` | `/api/v1/organizations/{organization_id}/tickets` | Customer Tickets | `-` | 200, 422 | List customer support tickets within the organization |
| `POST` | `/api/v1/organizations/{organization_id}/tickets` | Customer Tickets | `TicketCreateRequest` | 201, 422 | Create a new customer support ticket within the organization |
| `GET` | `/api/v1/organizations/{organization_id}/tickets/{ticket_id}` | Customer Tickets | `-` | 200, 422 | Get customer-safe details for a single support ticket |
| `GET` | `/api/v1/organizations/{organization_id}/tickets/{ticket_id}/attachments` | Customer Ticket Attachments | `-` | 200, 422 | List customer-visible attachments for an authorized ticket |
| `POST` | `/api/v1/organizations/{organization_id}/tickets/{ticket_id}/attachments` | Customer Ticket Attachments | `Body_post_customer_ticket_attachment_api_v1_organizations__organization_id__tickets__ticket_id__attachments_post` | 201, 422 | Upload a customer-visible attachment to an authorized ticket |
| `GET` | `/api/v1/organizations/{organization_id}/tickets/{ticket_id}/attachments/{attachment_id}/download` | Customer Ticket Attachments | `-` | 200, 422 | Download an authorized customer-visible ticket attachment |
| `GET` | `/api/v1/ready` | System | `-` | 200, 503 | Dependency readiness check |
