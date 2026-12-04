"""Explicitly allowlisted M06 agent capabilities."""

from __future__ import annotations

import platform
from typing import Any

from nexttrace_agent import __version__

ALLOWLISTED_CAPABILITIES: tuple[str, ...] = (
    "agent.health",
    "agent.version",
    "agent.platform_info",
)


class UnsupportedCapabilityError(ValueError):
    """Raised when a capability is outside the M06 allowlist."""


def is_capability_allowed(capability: str) -> bool:
    """Return True only for explicitly allowlisted M06 capabilities."""
    return capability in ALLOWLISTED_CAPABILITIES


def describe_safe_capability(capability: str) -> dict[str, Any]:
    """Return safe local metadata for an allowlisted capability without shell execution."""
    if capability == "agent.health":
        return {"status": "healthy"}
    if capability == "agent.version":
        return {"agent_version": __version__}
    if capability == "agent.platform_info":
        return {
            "os_family": platform.system(),
            "os_version": platform.release(),
            "architecture": platform.machine(),
        }
    raise UnsupportedCapabilityError(
        f"Capability '{capability}' is not allowlisted in M06."
    )
