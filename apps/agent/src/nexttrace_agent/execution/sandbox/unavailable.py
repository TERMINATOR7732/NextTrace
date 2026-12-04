"""Fail-closed sandbox provider used when Docker or an approved sandbox is unavailable."""

from __future__ import annotations

from nexttrace_agent.execution.models import SandboxOutcome, SandboxRequest


class UnavailableSandboxProvider:
    """Always fails closed with SANDBOX_UNAVAILABLE; never falls back to host execution."""

    def __init__(self, reason: str = "Docker sandbox is not available on this host.") -> None:
        self._reason = reason

    @property
    def provider_name(self) -> str:
        return "unavailable"

    def is_available(self) -> bool:
        return False

    def run_isolated(self, request: SandboxRequest) -> SandboxOutcome:
        return SandboxOutcome(
            status="sandbox_unavailable",
            sandbox_provider=self.provider_name,
            image_digest=None,
            duration_ms=0,
            output=None,
            error_code="SANDBOX_UNAVAILABLE",
            error_message=self._reason,
        )
