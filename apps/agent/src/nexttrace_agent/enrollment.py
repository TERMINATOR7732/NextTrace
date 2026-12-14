"""Agent enrollment, credential rotation, and local revocation lifecycle."""

from __future__ import annotations

from datetime import UTC, datetime

from nexttrace_agent import __version__
from nexttrace_agent.capabilities import ALLOWLISTED_CAPABILITIES
from nexttrace_agent.config import (
    AgentConfig,
    ConfigValidationError,
    save_agent_config,
)
from nexttrace_agent.identity import (
    DeviceIdentity,
    collect_host_platform_info,
    delete_identity,
    load_identity,
    save_identity,
)
from nexttrace_agent.platform.credentials import CredentialStore
from nexttrace_agent.transport import AgentHttpTransport, UnexpectedServerResponseError


class AlreadyEnrolledError(RuntimeError):
    """Raised when enrolling over an existing local device without explicit --force."""


def validate_enrollment_code_syntax(enrollment_code: str) -> str:
    """Validate basic non-secret pairing code format before sending over the network."""
    code = enrollment_code.strip()
    if len(code) < 8 or any(ch.isspace() for ch in code):
        raise ValueError(
            "Enrollment code must be at least 8 characters without spaces or line breaks."
        )
    return code


def enroll_agent(
    config: AgentConfig,
    *,
    enrollment_code: str,
    device_name: str | None = None,
    force: bool = False,
    allow_url_change: bool = False,
    transport: AgentHttpTransport | None = None,
    credential_store: CredentialStore | None = None,
) -> DeviceIdentity:
    """Exchange a one-time enrollment code for a protected per-device token."""
    code = validate_enrollment_code_syntax(enrollment_code)

    existing_identity = load_identity(config.identity_path)
    existing_token_file = config.credential_path.exists()
    if (existing_identity is not None or existing_token_file) and not force:
        raise AlreadyEnrolledError(
            "This workstation is already enrolled. Pass --force to re-enroll explicitly "
            "or run `revoke` first."
        )
    if (
        existing_identity is not None
        and existing_identity.api_base_url.rstrip("/") != config.api_base_url.rstrip("/")
        and not allow_url_change
    ):
        raise ConfigValidationError(
            "Enrollment API URL differs from the currently enrolled NextTrace server; "
            "pass --allow-url-change to switch servers."
        )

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
    save_agent_config(config)
    return identity


def rotate_agent_credential_locally(
    config: AgentConfig,
    *,
    transport: AgentHttpTransport | None = None,
    credential_store: CredentialStore | None = None,
) -> dict[str, str]:
    """Rotate the device Bearer credential with the server and replace DPAPI storage atomically."""
    identity = load_identity(config.identity_path)
    store = credential_store or CredentialStore(config.credential_path)
    current_token = store.load_token()
    if identity is None or current_token is None:
        raise RuntimeError("Agent is not enrolled; cannot rotate credential.")

    client = transport or AgentHttpTransport(config)
    response = client.request_json(
        "POST",
        "/api/v1/agent/rotate-credential",
        bearer_token=current_token,
        retryable=False,
    )
    data = response.data
    new_token = data.get("device_token")
    rotated_at = data.get("rotated_at")
    if (
        not isinstance(new_token, str)
        or not new_token.strip()
        or not isinstance(rotated_at, str)
    ):
        raise UnexpectedServerResponseError("Credential rotation response missing required fields.")

    store.save_token(new_token)
    return {
        "device_id": identity.device_id,
        "rotated_at": rotated_at,
    }


def revoke_local_enrollment(
    config: AgentConfig,
    *,
    credential_store: CredentialStore | None = None,
    purge_config: bool = False,
) -> None:
    """Clear local device credentials, runtime state, and identity state."""
    store = credential_store or CredentialStore(config.credential_path)
    store.delete_token()
    delete_identity(config.identity_path)
    if config.runtime_state_path.exists():
        config.runtime_state_path.unlink(missing_ok=True)
    if purge_config and config.config_path.exists():
        config.config_path.unlink(missing_ok=True)
