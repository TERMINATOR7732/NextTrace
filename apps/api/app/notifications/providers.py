"""Notification email delivery provider abstraction and safe implementations."""

from __future__ import annotations

import logging
import smtplib
import socket
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

from app.core.config import Settings
from app.models.enums import DeliveryAttemptOutcome

logger = logging.getLogger("app.notifications.providers")


@dataclass(frozen=True)
class EmailDeliveryResult:
    """Explicit outcome of an email delivery attempt.

    Note: SMTP / local_dev acceptance returns ACCEPTED, never claiming end-user inbox delivery.
    """

    outcome: DeliveryAttemptOutcome
    provider_name: str
    safe_error_code: str | None = None


class EmailDeliveryProvider(Protocol):
    """Provider contract for sending notification emails."""

    provider_name: str

    def deliver(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> EmailDeliveryResult: ...


class DisabledEmailProvider:
    """Fail-closed provider used when email delivery is disabled."""

    provider_name = "disabled"

    def deliver(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> EmailDeliveryResult:
        del to_email, subject, html_body, text_body
        return EmailDeliveryResult(
            outcome=DeliveryAttemptOutcome.CANCELLED,
            provider_name=self.provider_name,
            safe_error_code="email_disabled",
        )


class LocalDevEmailProvider:
    """Safe local development provider that records acceptance without network calls."""

    provider_name = "local_email_dev"

    def deliver(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> EmailDeliveryResult:
        del html_body, text_body
        # Never log recipient email body or sensitive content; log only safe acceptance metadata.
        logger.info(
            "Local dev email provider accepted message",
            extra={
                "provider": self.provider_name,
                "subject_len": len(subject),
                "has_to": bool(to_email),
            },
        )
        return EmailDeliveryResult(
            outcome=DeliveryAttemptOutcome.ACCEPTED,
            provider_name=self.provider_name,
            safe_error_code=None,
        )


class SmtpEmailProvider:
    """Configurable standard-library SMTP provider with strict timeouts and safe errors."""

    provider_name = "smtp"

    def __init__(self, settings: Settings) -> None:
        self._host = (settings.notification_smtp_host or "").strip()
        self._port = settings.notification_smtp_port
        self._username = settings.notification_smtp_username
        self._password = settings.notification_smtp_password
        self._use_tls = settings.notification_smtp_use_tls
        self._from_address = settings.notification_smtp_from_address
        self._timeout = settings.notification_smtp_timeout_seconds

    def deliver(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> EmailDeliveryResult:
        if not self._host:
            return EmailDeliveryResult(
                outcome=DeliveryAttemptOutcome.FAILED,
                provider_name=self.provider_name,
                safe_error_code="smtp_not_configured",
            )

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self._from_address
        msg["To"] = to_email
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")

        try:
            with smtplib.SMTP(self._host, self._port, timeout=self._timeout) as client:
                if self._use_tls:
                    client.starttls()
                if self._username and self._password:
                    client.login(self._username, self._password)
                client.send_message(msg)
            return EmailDeliveryResult(
                outcome=DeliveryAttemptOutcome.ACCEPTED,
                provider_name=self.provider_name,
                safe_error_code=None,
            )
        except TimeoutError:
            return EmailDeliveryResult(
                outcome=DeliveryAttemptOutcome.FAILED,
                provider_name=self.provider_name,
                safe_error_code="smtp_timeout",
            )
        except smtplib.SMTPAuthenticationError:
            return EmailDeliveryResult(
                outcome=DeliveryAttemptOutcome.FAILED,
                provider_name=self.provider_name,
                safe_error_code="smtp_auth_failed",
            )
        except (OSError, socket.gaierror, smtplib.SMTPConnectError):
            return EmailDeliveryResult(
                outcome=DeliveryAttemptOutcome.FAILED,
                provider_name=self.provider_name,
                safe_error_code="smtp_connect_failed",
            )
        except smtplib.SMTPException:
            return EmailDeliveryResult(
                outcome=DeliveryAttemptOutcome.FAILED,
                provider_name=self.provider_name,
                safe_error_code="smtp_send_failed",
            )


def get_email_provider(settings: Settings) -> EmailDeliveryProvider:
    """Resolve the configured email provider; defaults to disabled."""
    if (
        not settings.notification_email_enabled
        or settings.notification_email_provider == "disabled"
    ):
        return DisabledEmailProvider()
    if settings.notification_email_provider == "local_dev":
        return LocalDevEmailProvider()
    if settings.notification_email_provider == "smtp":
        return SmtpEmailProvider(settings)
    return DisabledEmailProvider()
