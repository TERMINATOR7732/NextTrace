"""Domain lifecycle and role-scope enumerations."""

from enum import StrEnum


class AccountType(StrEnum):
    """Distinguishes internal support staff from external customer accounts."""

    INTERNAL = "internal"
    CUSTOMER = "customer"


class AccountStatus(StrEnum):
    """Lifecycle status for user identity accounts."""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    DISABLED = "disabled"


class OrganizationStatus(StrEnum):
    """Lifecycle status for customer organizations."""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    DISABLED = "disabled"


class MembershipStatus(StrEnum):
    """Lifecycle status for a user's membership within a specific organization."""

    INVITED = "invited"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    REMOVED = "removed"


class RoleScope(StrEnum):
    """Separates global internal roles from organization-scoped customer roles."""

    GLOBAL_INTERNAL = "global_internal"
    ORGANIZATION = "organization"


class RoleKey(StrEnum):
    """Canonical NextTrace business role keys."""

    PLATFORM_ADMIN = "platform_admin"
    SUPPORT_MANAGER = "support_manager"
    PRODUCT_SUPPORT_ENGINEER = "product_support_engineer"
    CUSTOMER_ADMIN = "customer_admin"
    CUSTOMER_USER = "customer_user"


class ThrottleScope(StrEnum):
    """Scopes for durable login throttling buckets."""

    ACCOUNT = "account"
    IP = "ip"


class AuthAuditOutcome(StrEnum):
    """Outcome classification for authentication audit events."""

    SUCCESS = "success"
    FAILURE = "failure"


class AuthEventType(StrEnum):
    """Canonical authentication audit event types."""

    LOGIN_SUCCEEDED = "login_succeeded"
    LOGIN_FAILED = "login_failed"
    LOGIN_THROTTLED = "login_throttled"
    LOGIN_REJECTED_INACTIVE = "login_rejected_inactive"
    LOGOUT = "logout"
    SESSION_EXPIRED = "session_expired"
    SESSION_REVOKED = "session_revoked"
    AUTHZ_DENIED = "authz_denied"
    SUPPORT_ACCESS_GRANTED = "support_access_granted"
    SUPPORT_ACCESS_REVOKED = "support_access_revoked"
    AGENT_ENROLLMENT_CODE_CREATED = "agent_enrollment_code_created"
    AGENT_ENROLLMENT_CODE_REVOKED = "agent_enrollment_code_revoked"
    AGENT_ENROLLED = "agent_enrolled"
    AGENT_ENROLLMENT_FAILED = "agent_enrollment_failed"
    AGENT_CREDENTIAL_ROTATED = "agent_credential_rotated"
    AGENT_REVOKED = "agent_revoked"
    AGENT_AUTH_FAILED = "agent_auth_failed"
    DIAGNOSTIC_JOB_CREATED = "diagnostic_job_created"
    DIAGNOSTIC_JOB_CLAIMED = "diagnostic_job_claimed"
    DIAGNOSTIC_JOB_STARTED = "diagnostic_job_started"
    DIAGNOSTIC_JOB_COMPLETED = "diagnostic_job_completed"
    DIAGNOSTIC_JOB_FAILED = "diagnostic_job_failed"
    PLATFORM_ADMIN_BOOTSTRAPPED = "platform_admin_bootstrapped"
    DIAGNOSTIC_JOB_REJECTED = "diagnostic_job_rejected"
    DIAGNOSTIC_JOB_TIMED_OUT = "diagnostic_job_timed_out"
    DIAGNOSTIC_JOB_CANCELLED = "diagnostic_job_cancelled"
    DIAGNOSTIC_SANDBOX_UNAVAILABLE = "diagnostic_sandbox_unavailable"


class TicketStatus(StrEnum):
    """Customer-visible ticket lifecycle statuses."""

    NEW = "new"
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    WAITING_ON_CUSTOMER = "waiting_on_customer"
    RESOLVED = "resolved"
    CLOSED = "closed"


class TicketImpact(StrEnum):
    """Business impact levels for customer support tickets."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TicketCategory(StrEnum):
    """Categorization for customer support requests."""

    BUG = "bug"
    CONFIGURATION = "configuration"
    PERFORMANCE = "performance"
    SECURITY = "security"
    INTEGRATION = "integration"
    QUESTION = "question"


class CustomerTicketEventType(StrEnum):
    """Customer-visible ticket audit event types."""

    TICKET_CREATED = "ticket_created"
    STATUS_CHANGED = "status_changed"


class TicketPriority(StrEnum):
    """Internal engineering triage priority levels (distinct from customer impact)."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class TicketMessageVisibility(StrEnum):
    """Visibility classification separating internal notes from customer replies."""

    INTERNAL_NOTE = "internal_note"
    CUSTOMER_REPLY = "customer_reply"


class TicketActivityVisibility(StrEnum):
    """Visibility classification for append-only ticket activity timeline events."""

    INTERNAL_ONLY = "internal_only"
    CUSTOMER_VISIBLE = "customer_visible"


class TicketActivityType(StrEnum):
    """Canonical append-only ticket workflow activity event types."""

    TICKET_CREATED = "ticket_created"
    TICKET_ASSIGNED = "ticket_assigned"
    TICKET_REASSIGNED = "ticket_reassigned"
    STATUS_CHANGED = "status_changed"
    PRIORITY_CHANGED = "priority_changed"
    INTERNAL_NOTE_ADDED = "internal_note_added"
    CUSTOMER_REPLY_ADDED = "customer_reply_added"
    TICKET_RESOLVED = "ticket_resolved"
    TICKET_REOPENED = "ticket_reopened"
    TICKET_CLOSED = "ticket_closed"
    EVIDENCE_ADDED = "evidence_added"
    EVIDENCE_UPDATED = "evidence_updated"
    DIAGNOSTIC_JOB_CREATED = "diagnostic_job_created"
    DIAGNOSTIC_JOB_COMPLETED = "diagnostic_job_completed"
    DIAGNOSTIC_JOB_FAILED = "diagnostic_job_failed"
    PLATFORM_ADMIN_BOOTSTRAPPED = "platform_admin_bootstrapped"
    DIAGNOSTIC_JOB_CANCELLED = "diagnostic_job_cancelled"


class EvidenceCategory(StrEnum):
    """Categorization for internal investigation evidence records."""

    OBSERVATION = "observation"
    ERROR_MESSAGE = "error_message"
    CONFIGURATION_DETAIL = "configuration_detail"
    API_SUMMARY = "api_summary"
    LOG_EXCERPT = "log_excerpt"
    REPRODUCTION_STEP = "reproduction_step"
    ENVIRONMENT_DETAIL = "environment_detail"
    EXTERNAL_REFERENCE = "external_reference"


class EvidenceClassification(StrEnum):
    """Investigation relevance/confidence classification for evidence."""

    RELEVANT = "relevant"
    INCONCLUSIVE = "inconclusive"
    NEEDS_FOLLOW_UP = "needs_follow_up"


class EvidenceVisibility(StrEnum):
    """Visibility classification for investigation evidence (strictly internal-only in M05)."""

    INTERNAL_ONLY = "internal_only"


class AgentDeviceStatus(StrEnum):
    """Lifecycle status for enrolled local diagnostic agent devices."""

    ACTIVE = "active"
    REVOKED = "revoked"


class AgentJobStatus(StrEnum):
    """Lifecycle status for versioned diagnostic jobs."""

    PENDING = "pending"
    QUEUED = "queued"
    CLAIMED = "claimed"
    VALIDATING = "validating"
    RUNNING = "running"
    DELIVERED = "delivered"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    EXPIRED = "expired"
    REJECTED = "rejected"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"
    SANDBOX_UNAVAILABLE = "sandbox_unavailable"


class WorkbenchView(StrEnum):
    """Supported server-enforced PSE workbench queue views."""

    MY_QUEUE = "my_queue"
    TEAM_QUEUE = "team_queue"
    UNASSIGNED = "unassigned"
    WAITING_ON_CUSTOMER = "waiting_on_customer"
    RECENTLY_UPDATED = "recently_updated"


class SlaClockStatus(StrEnum):
    """Independent lifecycle state for a first-response or resolution SLA clock."""

    ACTIVE = "active"
    PAUSED = "paused"
    MET = "met"
    BREACHED = "breached"


class SlaMetric(StrEnum):
    """Target metric evaluated by an escalation level."""

    FIRST_RESPONSE = "first_response"
    RESOLUTION = "resolution"


class SlaEventType(StrEnum):
    """Append-only SLA and escalation audit event types."""

    POLICY_APPLIED = "policy_applied"
    POLICY_CHANGED = "policy_changed"
    FIRST_RESPONSE_MET = "first_response_met"
    RESOLUTION_MET = "resolution_met"
    SLA_PAUSED = "sla_paused"
    SLA_RESUMED = "sla_resumed"
    RESPONSE_APPROACHING = "response_approaching"
    RESPONSE_BREACHED = "response_breached"
    RESOLUTION_APPROACHING = "resolution_approaching"
    RESOLUTION_BREACHED = "resolution_breached"
    DEADLINE_RECALCULATED = "deadline_recalculated"
    ESCALATION_TRIGGERED = "escalation_triggered"
    ESCALATION_ACKNOWLEDGED = "escalation_acknowledged"
    ESCALATION_RESOLVED = "escalation_resolved"


class EscalationTargetType(StrEnum):
    """Supported internal escalation recipient targets."""

    ASSIGNED_PSE = "assigned_pse"
    SUPPORT_MANAGER = "support_manager"
    ORG_SUPPORT_LEAD = "org_support_lead"


class EscalationStatus(StrEnum):
    """Lifecycle status of a triggered ticket escalation."""

    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


class IncidentSeverity(StrEnum):
    """Operational severity classification for incidents."""

    SEV1 = "sev1"
    SEV2 = "sev2"
    SEV3 = "sev3"
    SEV4 = "sev4"


class IncidentStatus(StrEnum):
    """Lifecycle states for operational incidents."""

    DETECTED = "detected"
    INVESTIGATING = "investigating"
    IDENTIFIED = "identified"
    MITIGATING = "mitigating"
    MONITORING = "monitoring"
    RESOLVED = "resolved"
    CLOSED = "closed"


class IncidentEventType(StrEnum):
    """Append-only incident timeline event types."""

    INCIDENT_CREATED = "incident_created"
    STATUS_CHANGED = "status_changed"
    SEVERITY_CHANGED = "severity_changed"
    OWNER_ASSIGNED = "owner_assigned"
    INTERNAL_UPDATE_ADDED = "internal_update_added"
    CUSTOMER_UPDATE_PUBLISHED = "customer_update_published"
    MITIGATION_UPDATED = "mitigation_updated"
    TICKET_LINKED = "ticket_linked"
    TICKET_UNLINKED = "ticket_unlinked"
    EVIDENCE_LINKED = "evidence_linked"
    EVIDENCE_UNLINKED = "evidence_unlinked"
    PROBLEM_LINKED = "problem_linked"
    ORGANIZATION_LINKED = "organization_linked"
    POSTMORTEM_CREATED = "postmortem_created"
    POSTMORTEM_SUBMITTED = "postmortem_submitted"
    POSTMORTEM_APPROVED = "postmortem_approved"
    POSTMORTEM_REJECTED = "postmortem_rejected"
    POSTMORTEM_PUBLISHED = "postmortem_published"


class ProblemStatus(StrEnum):
    """Lifecycle states for underlying problem records."""

    NEW = "new"
    INVESTIGATING = "investigating"
    ROOT_CAUSE_IDENTIFIED = "root_cause_identified"
    KNOWN_ERROR = "known_error"
    FIX_IN_PROGRESS = "fix_in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"


class ProblemEventType(StrEnum):
    """Append-only problem timeline event types."""

    PROBLEM_CREATED = "problem_created"
    STATUS_CHANGED = "status_changed"
    OWNER_ASSIGNED = "owner_assigned"
    SUSPECTED_ROOT_CAUSE_UPDATED = "suspected_root_cause_updated"
    ROOT_CAUSE_CONFIRMED = "root_cause_confirmed"
    WORKAROUND_UPDATED = "workaround_updated"
    CORRECTIVE_ACTION_UPDATED = "corrective_action_updated"
    INCIDENT_LINKED = "incident_linked"
    INCIDENT_UNLINKED = "incident_unlinked"
    TICKET_LINKED = "ticket_linked"
    TICKET_UNLINKED = "ticket_unlinked"
    EVIDENCE_LINKED = "evidence_linked"
    EVIDENCE_UNLINKED = "evidence_unlinked"


class PostIncidentReviewStatus(StrEnum):
    """Approval and publication workflow for post-incident reviews."""

    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"


class CorrectiveActionStatus(StrEnum):
    """Execution status for post-incident corrective/preventive actions."""

    OPEN = "open"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ArticleType(StrEnum):
    """Classification of Knowledge Base articles."""

    TROUBLESHOOTING_GUIDE = "troubleshooting_guide"
    TECHNICAL_REFERENCE = "technical_reference"
    KNOWN_ERROR = "known_error"
    FAQ = "faq"
    CONFIGURATION_GUIDE = "configuration_guide"
    RESOLUTION_GUIDE = "resolution_guide"
    INTERNAL_PROCEDURE = "internal_procedure"


class KnowledgePublicationStatus(StrEnum):
    """Versioned publication lifecycle for articles and runbooks."""

    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    PUBLISHED = "published"
    ARCHIVED = "archived"
    SUPERSEDED = "superseded"


class KnowledgeVisibility(StrEnum):
    """Audience and tenant boundary classification for knowledge articles."""

    INTERNAL_ONLY = "internal_only"
    CUSTOMER_VISIBLE = "customer_visible"
    ORGANIZATION_RESTRICTED = "organization_restricted"


class KnowledgeEventType(StrEnum):
    """Append-only audit event types for Knowledge Base articles."""

    CREATED = "created"
    REVISION_CREATED = "revision_created"
    UPDATED = "updated"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"
    ARCHIVED = "archived"
    SUPERSEDED = "superseded"
    LINKED = "linked"
    UNLINKED = "unlinked"
    FEEDBACK_RECORDED = "feedback_recorded"
    OUTDATED_REPORTED = "outdated_reported"


class RunbookStepType(StrEnum):
    """Controlled step types for structured operational runbooks."""

    INSTRUCTION = "instruction"
    CHECK = "check"
    DECISION = "decision"
    VALIDATION = "validation"
    WARNING = "warning"
    APPROVAL_REQUIRED = "approval_required"
    MANUAL_ACTION = "manual_action"


class RunbookSessionStatus(StrEnum):
    """Execution lifecycle statuses for a runbook session."""

    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    ABANDONED = "abandoned"


class RunbookStepExecutionStatus(StrEnum):
    """Step-level state within a runbook execution session."""

    PENDING = "pending"
    COMPLETED = "completed"
    SKIPPED = "skipped"
    FAILED = "failed"
    VALIDATED = "validated"


class AttachmentVisibility(StrEnum):
    """Visibility boundary separating customer ticket files from internal evidence files."""

    CUSTOMER_VISIBLE = "customer_visible"
    INTERNAL_ONLY = "internal_only"


class AttachmentScanStatus(StrEnum):
    """Antivirus/content scan state; never falsely defaults to clean."""

    NOT_SCANNED = "not_scanned"
    PENDING_SCAN = "pending_scan"
    CLEAN = "clean"
    QUARANTINED = "quarantined"
    REJECTED = "rejected"


class AttachmentAvailabilityStatus(StrEnum):
    """Availability lifecycle for uploaded attachments."""

    AVAILABLE = "available"
    DELETED = "deleted"
    QUARANTINED = "quarantined"


class AttachmentAuditEventType(StrEnum):
    """Structured audit events recorded for attachment lifecycle operations."""

    UPLOADED = "uploaded"
    REJECTED = "rejected"
    DOWNLOADED = "downloaded"
    DELETED = "deleted"
    QUARANTINED = "quarantined"
    SCAN_UPDATED = "scan_updated"


class NotificationChannel(StrEnum):
    """Supported notification delivery channels."""

    IN_APP = "in_app"
    EMAIL = "email"


class NotificationAudience(StrEnum):
    """Strict separation between customer-facing and internal notifications."""

    CUSTOMER = "customer"
    INTERNAL = "internal"


class NotificationCategory(StrEnum):
    """Configurable notification preference categories."""

    TICKET_UPDATES = "ticket_updates"
    INCIDENT_UPDATES = "incident_updates"
    SLA_ESCALATIONS = "sla_escalations"
    KNOWLEDGE_REVIEWS = "knowledge_reviews"
    SECURITY_ALERTS = "security_alerts"


class NotificationEventType(StrEnum):
    """Controlled domain event types supported by the notification engine."""

    # Customer-facing events
    TICKET_CREATED = "ticket.created"
    TICKET_REPLY_RECEIVED = "ticket.reply_received"
    TICKET_STATUS_CHANGED = "ticket.status_changed"
    TICKET_ENGINEER_ASSIGNED = "ticket.engineer_assigned"
    TICKET_RESOLVED = "ticket.resolved"
    TICKET_CLOSED = "ticket.closed"
    TICKET_CUSTOMER_ACTION_REQUESTED = "ticket.customer_action_requested"
    INCIDENT_CUSTOMER_ANNOUNCEMENT = "incident.customer_announcement"
    INCIDENT_CUSTOMER_UPDATE = "incident.customer_update"

    # Internal support events
    INTERNAL_TICKET_ASSIGNED = "internal.ticket_assigned"
    INTERNAL_TICKET_UNASSIGNED_CREATED = "internal.ticket_unassigned_created"
    INTERNAL_TICKET_CUSTOMER_REPLY = "internal.ticket_customer_reply"
    INTERNAL_SLA_APPROACHING_BREACH = "internal.sla_approaching_breach"
    INTERNAL_SLA_BREACHED = "internal.sla_breached"
    INTERNAL_ESCALATION_CREATED = "internal.escalation_created"
    INTERNAL_ESCALATION_UPDATED = "internal.escalation_updated"
    INTERNAL_INCIDENT_CREATED = "internal.incident_created"
    INTERNAL_INCIDENT_SEVERITY_CHANGED = "internal.incident_severity_changed"
    INTERNAL_INCIDENT_ACTION_REQUIRED = "internal.incident_action_required"
    INTERNAL_KNOWLEDGE_REVIEW_ASSIGNED = "internal.knowledge_review_assigned"
    INTERNAL_RUNBOOK_REVIEW_ASSIGNED = "internal.runbook_review_assigned"

    # Mandatory security-critical notifications
    SECURITY_ALERT = "security.alert"


class OutboxDeliveryState(StrEnum):
    """Transactional outbox processing states."""

    PENDING = "pending"
    PROCESSING = "processing"
    DELIVERED = "delivered"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PERMANENTLY_FAILED = "permanently_failed"


class DeliveryAttemptOutcome(StrEnum):
    """Outcome recorded for each individual delivery attempt."""

    DELIVERED = "delivered"
    ACCEPTED = "accepted"
    FAILED = "failed"
    CANCELLED = "cancelled"
