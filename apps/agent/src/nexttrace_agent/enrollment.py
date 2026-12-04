"""Agent enrollment and local revocation lifecycle."""

from __future__ import annotations

from datetime import UTC, datetime

from nexttrace_agent import __version__
from nexttrace_agent.capabilities import ALLOWLISTED_CAPABILITIES
from nexttrace_agent.config import AgentConfig
from nexttrace_agent.identity import (
    DeviceIdentity,
    collect_host_platform_info,
    delete_identity,
    save_identity,
)
from nexttrace_agent.platform.credentials import CredentialStore
from nexttrace_agent.transport import AgentHttpTransport, UnexpectedServerResponseError


def enroll_agent(
    config: AgentConfig,
    *,
    enrollment_code: str,
    device_name: str | None = None,
    transport: AgentHttpTransport | None = None,
    credential_store: CredentialStore | None = None,
) -> DeviceIdentity:
    """Exchange a one-time enrollment code for a protected per-device token."""
    code = enrollment_code.strip()
    if not code:
        raise ValueError("Enrollment code cannot be empty.")

    host_info = collect_host_platform_info(device_name=device_name)
    client = transport or AgentHttpTransport(config)
    store = credential_store or CredentialStore(config.credential_path)

    response = client.request_json(
        "POST",
        "/api/v1/agent/enroll",
        payload={
            "enrollment_code": code,
            "device_name": host_info.device_name,
            "os_family": host_info.os_family,
            "os_version": host_info.os_version,
            "agent_version": __version__,
            "capabilities": list(ALLOWLISTED_CAPABILITIES),
        },
        retryable=False,
    )
    data = response.data
    device_id = data.get("device_id")
    device_token = data.get("device_token")
    returned_name = data.get("device_name")
    owner_display_name = data.get("owner_display_name")

    if (
        not isinstance(device_id, str)
        or not isinstance(device_token, str)
        or not isinstance(returned_name, str)
        or not isinstance(owner_display_name, str)
    ):
        raise UnexpectedServerResponseError("Enrollment response missing required fields.")

    identity = DeviceIdentity(
        device_id=device_id,
        device_name=returned_name,
        owner_display_name=owner_display_name,
        api_base_url=config.api_base_url,
        os_family=host_info.os_family,
        os_version=host_info.os_version,
        architecture=host_info.architecture,
        agent_version=__version__,
        enrolled_at=datetime.now(UTC).isoformat(),
    )
    store.save_token(device_token)
    save_identity(config.identity_path, identity)
    return identity


def revoke_local_enrollment(
    config: AgentConfig,
    *,
    credential_store: CredentialStore | None = None,
) -> None:
    """Clear local device credentials and identity state."""
    store = credential_store or CredentialStore(config.credential_path)
    store.delete_token()
    delete_identity(config.identity_path)
