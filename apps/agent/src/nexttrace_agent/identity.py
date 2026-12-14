"""Non-secret device identity metadata persisted locally by the agent."""

from __future__ import annotations

import json
import os
import platform
import socket
from dataclasses import asdict, dataclass
from pathlib import Path

from nexttrace_agent import __version__
from nexttrace_agent.platform.permissions import (
    restrict_directory_permissions,
    restrict_file_permissions,
)


@dataclass(frozen=True, slots=True)
class HostPlatformInfo:
    """Non-sensitive host OS and runtime metadata."""

    device_name: str
    os_family: str
    os_version: str
    architecture: str
    agent_version: str


def collect_host_platform_info(device_name: str | None = None) -> HostPlatformInfo:
    """Collect safe local host platform metadata."""
    resolved_name = (device_name or socket.gethostname() or "workstation").strip()[:128]
    return HostPlatformInfo(
        device_name=resolved_name,
        os_family=platform.system() or os.name,
        os_version=platform.release() or platform.version() or "unknown",
        architecture=platform.machine() or "unknown",
        agent_version=__version__,
    )


@dataclass(frozen=True, slots=True)
class DeviceIdentity:
    """Persisted non-secret metadata for an enrolled NextTrace agent."""

    device_id: str
    device_name: str
    owner_display_name: str
    api_base_url: str
    os_family: str
    os_version: str
    architecture: str
    agent_version: str
    enrolled_at: str

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, sort_keys=True)

    @classmethod
    def from_json(cls, raw: str) -> DeviceIdentity:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("Identity file must be a JSON object.")
        required = (
            "device_id",
            "device_name",
            "owner_display_name",
            "api_base_url",
            "os_family",
            "os_version",
            "architecture",
            "agent_version",
            "enrolled_at",
        )
        for field in required:
            if not isinstance(data.get(field), str) or not str(data[field]).strip():
                raise ValueError(f"Identity file missing valid field: {field}")
        return cls(
            device_id=data["device_id"],
            device_name=data["device_name"],
            owner_display_name=data["owner_display_name"],
            api_base_url=data["api_base_url"],
            os_family=data["os_family"],
            os_version=data["os_version"],
            architecture=data["architecture"],
            agent_version=data["agent_version"],
            enrolled_at=data["enrolled_at"],
        )


def save_identity(path: Path, identity: DeviceIdentity) -> None:
    """Persist non-secret device identity atomically with owner-only permissions."""
    restrict_directory_permissions(path.parent)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(identity.to_json(), encoding="utf-8")
    restrict_file_permissions(tmp_path)
    tmp_path.replace(path)
    restrict_file_permissions(path)


def load_identity(path: Path) -> DeviceIdentity | None:
    """Load persisted device identity if present."""
    if not path.exists():
        return None
    return DeviceIdentity.from_json(path.read_text(encoding="utf-8"))


def delete_identity(path: Path) -> None:
    """Delete persisted device identity if present."""
    if path.exists():
        path.unlink()
