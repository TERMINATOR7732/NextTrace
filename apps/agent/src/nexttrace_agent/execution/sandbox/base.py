"""Abstract SandboxProvider interface (fail-closed by default)."""

from __future__ import annotations

from typing import Protocol

from nexttrace_agent.execution.models import SandboxOutcome, SandboxRequest


class SandboxProvider(Protocol):
    """Protocol implemented by isolated diagnostic execution backends."""

    @property
    def provider_name(self) -> str: ...

    def is_available(self) -> bool: ...

    def run_isolated(self, request: SandboxRequest) -> SandboxOutcome: ...
