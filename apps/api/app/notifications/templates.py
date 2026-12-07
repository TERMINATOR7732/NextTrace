"""Versioned, sanitized notification templates and HTML-escaped email rendering."""

from __future__ import annotations

import html
from dataclasses import dataclass
from typing import Any

from app.models.enums import NotificationEventType

PAYLOAD_VERSION = 1


@dataclass(frozen=True)
class RenderedNotificationCopy:
    """Bounded, non-sensitive notification copy safe for DB storage and UI display."""

    title: str
    safe_summary: str


def _truncate(value: str, limit: int) -> str:
    cleaned = " ".join(str(value).split())
    if len(cleaned) <= limit:
        return cleaned
    return f"{cleaned[: limit - 3]}..."


def _safe_var(template_vars: dict[str, Any], key: str, default: str = "") -> str:
    raw = template_vars.get(key)
    if raw is None:
        return default
    return " ".join(str(raw).split())


def build_notification_copy(
    event_type: NotificationEventType,
    template_vars: dict[str, Any],
) -> RenderedNotificationCopy:
    """Build concise, non-sensitive title & summary for a notification event.

    Never embeds raw ticket descriptions, internal notes, diagnostic outputs, or evidence bodies.
    """
    ref = _safe_var(template_vars, "reference", "Ticket")
    status_val = _safe_var(template_vars, "status", "updated")
    engineer = _safe_var(template_vars, "engineer_name", "a support engineer")
    incident_ref = _safe_var(template_vars, "incident_reference", "Incident")
    severity = _safe_var(template_vars, "severity", "updated")
    kb_ref = _safe_var(template_vars, "kb_reference", "Knowledge item")

    mapping: dict[NotificationEventType, tuple[str, str]] = {
        NotificationEventType.TICKET_CREATED: (
            f"Ticket {ref} created",
            f"Your support ticket {ref} has been received and queued for triage.",
        ),
        NotificationEventType.TICKET_REPLY_RECEIVED: (
            f"New reply on {ref}",
            f"Support posted a new customer-visible reply on ticket {ref}.",
        ),
        NotificationEventType.TICKET_STATUS_CHANGED: (
            f"Ticket {ref} status: {status_val}",
            f"Ticket {ref} transitioned to status '{status_val}'.",
        ),
        NotificationEventType.TICKET_ENGINEER_ASSIGNED: (
            f"Engineer assigned to {ref}",
            f"{engineer} has been assigned to your ticket {ref}.",
        ),
        NotificationEventType.TICKET_RESOLVED: (
            f"Ticket {ref} resolved",
            f"Your support ticket {ref} has been marked as resolved.",
        ),
        NotificationEventType.TICKET_CLOSED: (
            f"Ticket {ref} closed",
            f"Your support ticket {ref} has been closed.",
        ),
        NotificationEventType.TICKET_CUSTOMER_ACTION_REQUESTED: (
            f"Action requested on {ref}",
            f"Support is waiting on your input for ticket {ref}.",
        ),
        NotificationEventType.INCIDENT_CUSTOMER_ANNOUNCEMENT: (
            f"Service announcement: {incident_ref}",
            f"A customer-visible service announcement was published for {incident_ref}.",
        ),
        NotificationEventType.INCIDENT_CUSTOMER_UPDATE: (
            f"Service update: {incident_ref}",
            f"A new customer-visible update was published for {incident_ref}.",
        ),
        NotificationEventType.INTERNAL_TICKET_ASSIGNED: (
            f"Assigned ticket {ref}",
            f"Ticket {ref} has been assigned to you for investigation.",
        ),
        NotificationEventType.INTERNAL_TICKET_UNASSIGNED_CREATED: (
            f"New unassigned ticket {ref}",
            f"A new support ticket {ref} requires triage in your authorized organization.",
        ),
        NotificationEventType.INTERNAL_TICKET_CUSTOMER_REPLY: (
            f"Customer update on {ref}",
            f"A customer-facing update occurred on ticket {ref}.",
        ),
        NotificationEventType.INTERNAL_SLA_APPROACHING_BREACH: (
            f"SLA warning on {ref}",
            f"Ticket {ref} is approaching its SLA deadline.",
        ),
        NotificationEventType.INTERNAL_SLA_BREACHED: (
            f"SLA breached on {ref}",
            f"Ticket {ref} has breached its SLA target.",
        ),
        NotificationEventType.INTERNAL_ESCALATION_CREATED: (
            f"Escalation triggered on {ref}",
            f"An SLA escalation was created for ticket {ref}.",
        ),
        NotificationEventType.INTERNAL_ESCALATION_UPDATED: (
            f"Escalation updated on {ref}",
            f"An escalation for ticket {ref} was {status_val}.",
        ),
        NotificationEventType.INTERNAL_INCIDENT_CREATED: (
            f"Incident {incident_ref} created",
            f"Operational incident {incident_ref} ({severity}) was created.",
        ),
        NotificationEventType.INTERNAL_INCIDENT_SEVERITY_CHANGED: (
            f"Incident {incident_ref} severity: {severity}",
            f"Incident {incident_ref} severity changed to {severity}.",
        ),
        NotificationEventType.INTERNAL_INCIDENT_ACTION_REQUIRED: (
            f"Incident action required: {incident_ref}",
            f"Incident {incident_ref} has an operational update requiring support action.",
        ),
        NotificationEventType.INTERNAL_KNOWLEDGE_REVIEW_ASSIGNED: (
            f"Article review requested: {kb_ref}",
            f"Knowledge article {kb_ref} was submitted for peer review.",
        ),
        NotificationEventType.INTERNAL_RUNBOOK_REVIEW_ASSIGNED: (
            f"Runbook review requested: {kb_ref}",
            f"Operational runbook {kb_ref} was submitted for review.",
        ),
        NotificationEventType.SECURITY_ALERT: (
            _safe_var(template_vars, "alert_title", "Platform security notice"),
            _safe_var(
                template_vars,
                "alert_summary",
                "A security-critical account event occurred.",
            ),
        ),
    }

    title, summary = mapping[event_type]
    return RenderedNotificationCopy(
        title=_truncate(title, 200),
        safe_summary=_truncate(summary, 500),
    )


def render_email_message(
    *,
    title: str,
    safe_summary: str,
    resource_path: str | None,
) -> tuple[str, str, str]:
    """Render subject, HTML-escaped body, and plain-text email body."""
    subject = f"[NextTrace] {_truncate(title, 140)}"
    escaped_title = html.escape(title, quote=True)
    escaped_summary = html.escape(safe_summary, quote=True)
    escaped_path = html.escape(resource_path, quote=True) if resource_path else None

    link_html = (
        f'<p>Resource path: <code>{escaped_path}</code></p>' if escaped_path else ""
    )
    html_body = (
        "<!doctype html><html><body>"
        f"<h2>{escaped_title}</h2>"
        f"<p>{escaped_summary}</p>"
        f"{link_html}"
        "<p><small>Sign in to NextTrace to view full authorized details.</small></p>"
        "</body></html>"
    )

    link_text = f"\nResource path: {resource_path}" if resource_path else ""
    text_body = (
        f"{title}\n\n{safe_summary}{link_text}\n\n"
        "Sign in to NextTrace to view full authorized details."
    )
    return subject, html_body, text_body
