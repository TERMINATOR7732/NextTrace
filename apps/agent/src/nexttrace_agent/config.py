"""Validated configuration for the NextTrace local diagnostic agent."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from nexttrace_agent.platform.permissions import (
    restrict_directory_permissions,
    restrict_file_permissions,
)

_FORBIDDEN_CONFIG_KEYS = frozenset(
    {
        "device_token",
        "enrollment_code",
        "token",
        "secret",
        "password",
        "authorization",
        "bearer",
    }
)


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
    def config_path(self) -> Path:
        return self.state_dir / "config.json"

    @property
    def identity_path(self) -> Path:
        return self.state_dir / "identity.json"

    @property
    def credential_path(self) -> Path:
        return self.state_dir / "device_token.bin"

    @property
    def runtime_state_path(self) -> Path:
        return self.state_dir / "runtime_state.json"

    @property
    def log_dir(self) -> Path:
        return self.state_dir / "logs"

    def to_non_secret_dict(self) -> dict[str, Any]:
        """Serialize non-secret operational settings for persistence."""
        return {
            "api_base_url": self.api_base_url,
            "request_timeout_seconds": self.request_timeout_seconds,
            "heartbeat_interval_seconds": self.heartbeat_interval_seconds,
            "poll_interval_seconds": self.poll_interval_seconds,
            "max_retries": self.max_retries,
            "backoff_base_seconds": self.backoff_base_seconds,
            "max_response_bytes": self.max_response_bytes,
            "verify_tls": True,
            "ca_bundle_path": str(self.ca_bundle_path) if self.ca_bundle_path is not None else None,
            "allow_insecure_localhost_http": self.allow_insecure_localhost_http,
        }


def save_agent_config(config: AgentConfig) -> Path:
    """Persist validated non-secret agent configuration with restrictive OS permissions."""
    restrict_directory_permissions(config.state_dir)
    payload = json.dumps(config.to_non_secret_dict(), indent=2, sort_keys=True)
    tmp_path = config.config_path.with_suffix(".tmp")
    tmp_path.write_text(payload, encoding="utf-8")
    restrict_file_permissions(tmp_path)
    tmp_path.replace(config.config_path)
    restrict_file_permissions(config.config_path)
    return config.config_path


def load_agent_config(
    state_dir: Path,
    *,
    overrides: dict[str, Any] | None = None,
) -> AgentConfig | None:
    """Load persisted non-secret config.json, rejecting any embedded credentials or secrets."""
    cfg_file = state_dir / "config.json"
    if not cfg_file.exists():
        return None
    try:
        raw_data = json.loads(cfg_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigValidationError(f"Invalid config.json format: {exc}") from exc
    if not isinstance(raw_data, dict):
        raise ConfigValidationError("config.json must contain a JSON object.")

    for key in raw_data:
        if str(key).strip().lower() in _FORBIDDEN_CONFIG_KEYS:
            raise ConfigValidationError(
                f"config.json must not contain secret or credential key {key!r}."
            )

    merged: dict[str, Any] = dict(raw_data)
    if overrides:
        for k, v in overrides.items():
            if v is not None:
                merged[k] = v

    api_base_url = merged.get("api_base_url")
    if not isinstance(api_base_url, str) or not api_base_url.strip():
        raise ConfigValidationError("config.json missing valid api_base_url.")

    ca_raw = merged.get("ca_bundle_path")
    ca_path = Path(ca_raw) if isinstance(ca_raw, str) and ca_raw.strip() else (
        ca_raw if isinstance(ca_raw, Path) else None
    )

    return AgentConfig(
        api_base_url=api_base_url,
        state_dir=state_dir,
        request_timeout_seconds=float(merged.get("request_timeout_seconds", 10.0)),
        heartbeat_interval_seconds=int(merged.get("heartbeat_interval_seconds", 30)),
        poll_interval_seconds=int(merged.get("poll_interval_seconds", 15)),
        max_retries=int(merged.get("max_retries", 3)),
        backoff_base_seconds=float(merged.get("backoff_base_seconds", 0.5)),
        max_response_bytes=int(merged.get("max_response_bytes", 262_144)),
        verify_tls=bool(merged.get("verify_tls", True)),
        ca_bundle_path=ca_path,
        allow_insecure_localhost_http=bool(merged.get("allow_insecure_localhost_http", False)),
    )
