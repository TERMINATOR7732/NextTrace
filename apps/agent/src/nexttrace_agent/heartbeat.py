"""Heartbeat payload builder and sender for the NextTrace local agent."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from nexttrace_agent import __version__
from nexttrace_agent.capabilities import ALLOWLISTED_CAPABILITIES
from nexttrace_agent.identity import collect_host_platform_info
from nexttrace_agent.transport import AgentHttpTransport, UnexpectedServerResponseError


@dataclass(frozen=True, slots=True)
class HeartbeatAck:
    """Parsed acknowledgement returned by POST /api/v1/agent/heartbeat."""

    device_id: str
    status: str
    last_seen_at: str
    heartbeat_interval_seconds: int


def build_heartbeat_payload(
    *,
    agent_version: str = __version__,
    os_family: str | None = None,
    os_version: str | None = None,
    health_status: str = "healthy",
    capabilities: tuple[str, ...] = ALLOWLISTED_CAPABILITIES,
) -> dict[str, Any]:
    """Build a strict M06 heartbeat request payload with no sensitive host data."""
    host = collect_host_platform_info()
    return {
        "agent_version": agent_version,
        "os_family": os_family or host.os_family,
        "os_version": os_version or host.os_version,
        "health_status": health_status,
        "capabilities": list(capabilities),
    }


def send_heartbeat(
    transport: AgentHttpTransport,
    *,
    bearer_token: str,
) -> HeartbeatAck:
    """Send a heartbeat to the NextTrace backend and validate the acknowledgement."""
    response = transport.request_json(
        "POST",
        "/api/v1/agent/heartbeat",
        payload=build_heartbeat_payload(),
        bearer_token=bearer_token,
        retryable=True,
    )
    data = response.data
    device_id = data.get("device_id")
    status = data.get("status")
    last_seen_at = data.get("last_seen_at")
    interval = data.get("heartbeat_interval_seconds")
    if (
        not isinstance(device_id, str)
        or not isinstance(status, str)
        or not isinstance(last_seen_at, str)
        or not isinstance(interval, int)
    ):
        raise UnexpectedServerResponseError("Heartbeat response missing required fields.")
    return HeartbeatAck(
        device_id=device_id,
        status=status,
        last_seen_at=last_seen_at,
        heartbeat_interval_seconds=interval,
    )
