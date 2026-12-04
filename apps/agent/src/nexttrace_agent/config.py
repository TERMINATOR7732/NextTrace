"""Validated configuration for the NextTrace local diagnostic agent."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse


class ConfigValidationError(ValueError):
    """Raised when agent configuration fails validation."""


def default_state_dir() -> Path:
    """Return the platform-appropriate local state directory for the agent."""
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / "NextTrace" / "Agent"
        return Path.home() / "AppData" / "Local" / "NextTrace" / "Agent"
    xdg_state = os.environ.get("XDG_STATE_HOME")
    if xdg_state:
        return Path(xdg_state) / "nexttrace-agent"
    return Path.home() / ".local" / "state" / "nexttrace-agent"


def validate_api_base_url(url: str, *, allow_insecure_localhost_http: bool = False) -> str:
    """Validate and normalize the NextTrace API base URL."""
    stripped = url.strip().rstrip("/")
    parsed = urlparse(stripped)
    if not parsed.scheme or not parsed.netloc:
        raise ConfigValidationError("API base URL must include scheme and host.")
    if parsed.username or parsed.password:
        raise ConfigValidationError("API base URL must not contain embedded credentials.")
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if scheme == "https":
        return stripped
    if scheme == "http" and allow_insecure_localhost_http and host in {"127.0.0.1", "localhost"}:
        return stripped
    raise ConfigValidationError("API base URL must use HTTPS.")


@dataclass(frozen=True, slots=True)
class AgentConfig:
    """Immutable validated configuration for the local agent."""

    api_base_url: str
    state_dir: Path
    request_timeout_seconds: float = 10.0
    heartbeat_interval_seconds: int = 30
    poll_interval_seconds: int = 15
    max_retries: int = 3
    backoff_base_seconds: float = 0.5
    max_response_bytes: int = 262_144
    verify_tls: bool = True
    ca_bundle_path: Path | None = None
    allow_insecure_localhost_http: bool = False

    def __post_init__(self) -> None:
        normalized_url = validate_api_base_url(
            self.api_base_url,
            allow_insecure_localhost_http=self.allow_insecure_localhost_http,
        )
        object.__setattr__(self, "api_base_url", normalized_url)
        if not self.verify_tls:
            raise ConfigValidationError("TLS verification cannot be disabled in M06.")
        if self.request_timeout_seconds <= 0 or self.request_timeout_seconds > 60:
            raise ConfigValidationError("request_timeout_seconds must be between 0 and 60.")
        if self.heartbeat_interval_seconds < 5 or self.heartbeat_interval_seconds > 3600:
            raise ConfigValidationError("heartbeat_interval_seconds must be between 5 and 3600.")
        if self.poll_interval_seconds < 5 or self.poll_interval_seconds > 3600:
            raise ConfigValidationError("poll_interval_seconds must be between 5 and 3600.")
        if self.max_retries < 0 or self.max_retries > 5:
            raise ConfigValidationError("max_retries must be between 0 and 5.")
        if self.backoff_base_seconds < 0:
            raise ConfigValidationError("backoff_base_seconds must be non-negative.")
        if self.max_response_bytes < 1024 or self.max_response_bytes > 4_194_304:
            raise ConfigValidationError("max_response_bytes must be within safe bounds.")
        if self.ca_bundle_path is not None and not self.ca_bundle_path.is_file():
            raise ConfigValidationError("ca_bundle_path does not point to an existing file.")

    @property
    def identity_path(self) -> Path:
        return self.state_dir / "identity.json"

    @property
    def credential_path(self) -> Path:
        return self.state_dir / "device_token.bin"

    @property
    def log_dir(self) -> Path:
        return self.state_dir / "logs"
