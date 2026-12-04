"""Server-side diagnostic capability registry, parameter validation, and target policy."""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.domain_errors import DomainValidationError, RoleScopeViolationError
from app.models.agent import OrganizationDiagnosticTargetPolicy

_HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"
)

_DISALLOWED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "metadata.google.internal",
        "169.254.169.254",
    }
)

_ALLOWED_TLS_PORTS = frozenset({443, 8443})

_FORBIDDEN_PARAM_KEYS = frozenset(
    {
        "command",
        "cmd",
        "shell",
        "script",
        "powershell",
        "bash",
        "args",
        "argv",
        "executable",
        "entrypoint",
        "image",
        "eval",
        "exec",
    }
)


class HttpHealthCheckParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(..., min_length=10, max_length=512)
    method: Literal["GET", "HEAD"] = "HEAD"

    @field_validator("url")
    @classmethod
    def _validate_url(cls, value: str) -> str:
        cleaned = value.strip()
        parsed = urlparse(cleaned)
        if parsed.scheme.lower() != "https":
            raise ValueError("Only HTTPS URLs are permitted for diagnostic.http_health_check.")
        if parsed.username or parsed.password:
            raise ValueError("URL credentials are forbidden.")
        if not parsed.hostname:
            raise ValueError("URL must include a valid hostname.")
        if parsed.port is not None and parsed.port not in _ALLOWED_TLS_PORTS:
            raise ValueError("Only ports 443 and 8443 are permitted.")
        return cleaned


class DnsLookupParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hostname: str = Field(..., min_length=1, max_length=253)
    record_types: list[Literal["A", "AAAA"]] = Field(default=["A", "AAAA"])

    @field_validator("hostname")
    @classmethod
    def _validate_hostname(cls, value: str) -> str:
        return validate_hostname_syntax(value)

    @field_validator("record_types")
    @classmethod
    def _validate_records(cls, value: list[Literal["A", "AAAA"]]) -> list[Literal["A", "AAAA"]]:
        if not value:
            raise ValueError("At least one record type (A or AAAA) is required.")
        deduped: list[Literal["A", "AAAA"]] = []
        for item in value:
            if item not in deduped:
                deduped.append(item)
        return deduped


class TlsCertificateInspectParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hostname: str = Field(..., min_length=1, max_length=253)
    port: int = Field(default=443)

    @field_validator("hostname")
    @classmethod
    def _validate_hostname(cls, value: str) -> str:
        return validate_hostname_syntax(value)

    @field_validator("port")
    @classmethod
    def _validate_port(cls, value: int) -> int:
        if value not in _ALLOWED_TLS_PORTS:
            raise ValueError("Only ports 443 and 8443 are permitted.")
        return value


class LogPatternAnalysisParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    log_excerpt: str = Field(..., min_length=1, max_length=16384)
    rule_set: Literal["all", "http_errors", "tls_handshake", "auth_failures"] = "all"


@dataclass(frozen=True, slots=True)
class DiagnosticCapabilitySpec:
    """Authoritative metadata and validation contract for a diagnostic capability."""

    capability_id: str
    version: str
    name: str
    description: str
    risk_classification: Literal["low", "medium"]
    required_permission: str
    timeout_seconds: int
    output_limit_bytes: int
    requires_sandbox: bool
    requires_network: bool
    param_model: type[BaseModel]


CAPABILITY_REGISTRY: dict[str, DiagnosticCapabilitySpec] = {
    "diagnostic.http_health_check": DiagnosticCapabilitySpec(
        capability_id="diagnostic.http_health_check",
        version="1.0.0",
        name="HTTPS Endpoint Health Check",
        description="Checks one approved HTTPS endpoint (GET/HEAD) and reports status and timing.",
        risk_classification="low",
        required_permission="support.diagnostics.execute",
        timeout_seconds=10,
        output_limit_bytes=32768,
        requires_sandbox=True,
        requires_network=True,
        param_model=HttpHealthCheckParams,
    ),
    "diagnostic.dns_lookup": DiagnosticCapabilitySpec(
        capability_id="diagnostic.dns_lookup",
        version="1.0.0",
        name="DNS Record Lookup",
        description="Resolves bounded A/AAAA DNS records for one validated hostname.",
        risk_classification="low",
        required_permission="support.diagnostics.execute",
        timeout_seconds=5,
        output_limit_bytes=16384,
        requires_sandbox=True,
        requires_network=True,
        param_model=DnsLookupParams,
    ),
    "diagnostic.tls_certificate_inspect": DiagnosticCapabilitySpec(
        capability_id="diagnostic.tls_certificate_inspect",
        version="1.0.0",
        name="TLS Certificate Inspection",
        description="Inspects the X.509 certificate chain metadata for one approved HTTPS host.",
        risk_classification="low",
        required_permission="support.diagnostics.execute",
        timeout_seconds=10,
        output_limit_bytes=16384,
        requires_sandbox=True,
        requires_network=True,
        param_model=TlsCertificateInspectParams,
    ),
    "diagnostic.log_pattern_analysis": DiagnosticCapabilitySpec(
        capability_id="diagnostic.log_pattern_analysis",
        version="1.0.0",
        name="Log Pattern Analysis",
        description="Analyzes a supplied log excerpt offline using predefined, redacted rules.",
        risk_classification="low",
        required_permission="support.diagnostics.execute",
        timeout_seconds=5,
        output_limit_bytes=32768,
        requires_sandbox=True,
        requires_network=False,
        param_model=LogPatternAnalysisParams,
    ),
}


def validate_hostname_syntax(hostname: str) -> str:
    cleaned = hostname.strip().lower().rstrip(".")
    if not cleaned or not _HOSTNAME_RE.match(cleaned):
        raise ValueError("Invalid target hostname format.")
    return cleaned


def is_ip_public_and_routable(ip_str: str) -> bool:
    """Return True only if ip_str is a global, non-private, non-loopback, non-reserved address."""
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    if (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    ):
        return False
    return True


def _reject_forbidden_keys(obj: Any) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            if str(key).lower() in _FORBIDDEN_PARAM_KEYS:
                raise DomainValidationError(
                    f"Disallowed command/execution parameter key: {key!r}"
                )
            _reject_forbidden_keys(value)
    elif isinstance(obj, list):
        for item in obj:
            _reject_forbidden_keys(item)


def validate_and_authorize_diagnostic_request(
    session: Session,
    *,
    organization_id: Any,
    capability_id: str,
    raw_parameters: dict[str, Any],
) -> tuple[DiagnosticCapabilitySpec, dict[str, Any], dict[str, Any]]:
    """Validate capability, parameter schema, and server-side target authorization policy."""
    spec = CAPABILITY_REGISTRY.get(capability_id)
    if spec is None:
        raise DomainValidationError(f"Unsupported diagnostic capability: {capability_id}")

    _reject_forbidden_keys(raw_parameters)
    try:
        validated = spec.param_model.model_validate(raw_parameters)
    except Exception as exc:
        raise DomainValidationError(f"Invalid parameters for {capability_id}: {exc}") from exc

    params_dict = validated.model_dump(mode="json")
    if not spec.requires_network:
        return spec, params_dict, {"requires_network": False, "allowed_hosts": []}

    target_host: str
    target_port: int | None = None
    if capability_id == "diagnostic.http_health_check":
        parsed = urlparse(params_dict["url"])
        target_host = validate_hostname_syntax(parsed.hostname or "")
        target_port = parsed.port or 443
    elif capability_id == "diagnostic.dns_lookup":
        target_host = params_dict["hostname"]
        target_port = None
    else:
        target_host = params_dict["hostname"]
        target_port = int(params_dict.get("port", 443))

    # Check if host is a literal IP address
    is_literal_ip = False
    try:
        ipaddress.ip_address(target_host)
        is_literal_ip = True
    except ValueError:
        is_literal_ip = False

    policy = session.scalar(
        select(OrganizationDiagnosticTargetPolicy).where(
            OrganizationDiagnosticTargetPolicy.organization_id == organization_id,
            OrganizationDiagnosticTargetPolicy.allowed_hostname == target_host,
        )
    )

    if target_host in _DISALLOWED_HOSTNAMES or target_host.endswith(
        (".local", ".internal", ".localhost")
    ):
        if policy is None or not policy.allow_private_network:
            raise RoleScopeViolationError(
                f"Target host '{target_host}' is blocked by diagnostic target policy."
            )

    if is_literal_ip and not is_ip_public_and_routable(target_host):
        if policy is None or not policy.allow_private_network:
            raise RoleScopeViolationError(
                f"Private or non-routable IP target '{target_host}' is not permitted."
            )

    if policy is not None and target_port is not None and policy.allowed_ports_json:
        if target_port not in policy.allowed_ports_json:
            raise RoleScopeViolationError(
                f"Target port {target_port} is not permitted for '{target_host}'."
            )

    target_policy_snapshot: dict[str, Any] = {
        "requires_network": True,
        "allowed_hosts": [target_host],
        "allowed_ports": [target_port] if target_port is not None else [],
        "allow_private_network": bool(policy.allow_private_network) if policy else False,
    }
    return spec, params_dict, target_policy_snapshot
