"""Strict local parameter and target policy validation before any sandbox starts."""

from __future__ import annotations

import ipaddress
import re
from typing import Any
from urllib.parse import urlparse

from nexttrace_agent.execution.models import DiagnosticToolSpec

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

_FORBIDDEN_KEYS = frozenset(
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


class ParameterValidationError(ValueError):
    """Raised when job parameters fail local schema or target policy validation."""


def is_public_ip(ip_str: str) -> bool:
    """Return True only if ip_str is a global, non-private, non-loopback, non-reserved IP."""
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return not (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def _reject_forbidden_keys(obj: Any) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            if str(key).lower() in _FORBIDDEN_KEYS:
                raise ParameterValidationError(
                    f"Rejected disallowed command/execution field: {key!r}"
                )
            _reject_forbidden_keys(value)
    elif isinstance(obj, list):
        for item in obj:
            _reject_forbidden_keys(item)


def _validate_hostname(raw: Any) -> str:
    if not isinstance(raw, str):
        raise ParameterValidationError("hostname must be a string.")
    cleaned = raw.strip().lower().rstrip(".")
    if not cleaned or not _HOSTNAME_RE.match(cleaned):
        raise ParameterValidationError("Invalid hostname syntax.")
    return cleaned


def _validate_target_policy(
    host: str,
    port: int | None,
    target_policy: dict[str, Any] | None,
) -> None:
    allow_private = bool(target_policy and target_policy.get("allow_private_network") is True)
    if target_policy is not None:
        allowed_hosts = target_policy.get("allowed_hosts")
        if isinstance(allowed_hosts, list) and allowed_hosts and host not in allowed_hosts:
            raise ParameterValidationError(f"Target host '{host}' is not in job target_policy.")
        allowed_ports = target_policy.get("allowed_ports")
        if (
            port is not None
            and isinstance(allowed_ports, list)
            and allowed_ports
            and port not in allowed_ports
        ):
            raise ParameterValidationError(f"Target port {port} is not in job target_policy.")

    if not allow_private:
        if host in _DISALLOWED_HOSTNAMES or host.endswith((".local", ".internal", ".localhost")):
            raise ParameterValidationError(f"Blocked internal/reserved target hostname: '{host}'.")
        try:
            ipaddress.ip_address(host)
            is_ip = True
        except ValueError:
            is_ip = False
        if is_ip and not is_public_ip(host):
            raise ParameterValidationError(f"Blocked non-public IP target: '{host}'.")


def validate_diagnostic_parameters(
    spec: DiagnosticToolSpec,
    raw_parameters: dict[str, Any],
    *,
    target_policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate and normalize job parameters locally before starting a sandbox."""
    if not isinstance(raw_parameters, dict):
        raise ParameterValidationError("Job parameters must be a JSON object.")
    _reject_forbidden_keys(raw_parameters)

    cap = spec.capability_id
    if cap == "diagnostic.http_health_check":
        if set(raw_parameters.keys()) - {"url", "method"}:
            raise ParameterValidationError("Unexpected parameter keys for http_health_check.")
        raw_url = raw_parameters.get("url")
        if not isinstance(raw_url, str) or not (10 <= len(raw_url.strip()) <= 512):
            raise ParameterValidationError("url must be a valid HTTPS URL.")
        cleaned_url = raw_url.strip()
        parsed = urlparse(cleaned_url)
        if parsed.scheme.lower() != "https" or not parsed.hostname:
            raise ParameterValidationError("Only HTTPS URLs with a hostname are permitted.")
        if parsed.username or parsed.password:
            raise ParameterValidationError("URL credentials are forbidden.")
        port = parsed.port or 443
        if port not in _ALLOWED_TLS_PORTS:
            raise ParameterValidationError("Only ports 443 and 8443 are permitted.")
        host = _validate_hostname(parsed.hostname)
        _validate_target_policy(host, port, target_policy)
        method = raw_parameters.get("method", "HEAD")
        if method not in {"GET", "HEAD"}:
            raise ParameterValidationError("Only GET and HEAD methods are permitted.")
        return {"url": cleaned_url, "method": method}

    if cap == "diagnostic.dns_lookup":
        if set(raw_parameters.keys()) - {"hostname", "record_types"}:
            raise ParameterValidationError("Unexpected parameter keys for dns_lookup.")
        host = _validate_hostname(raw_parameters.get("hostname"))
        _validate_target_policy(host, None, target_policy)
        raw_types = raw_parameters.get("record_types", ["A", "AAAA"])
        if not isinstance(raw_types, list) or not raw_types:
            raise ParameterValidationError("record_types must be a non-empty list.")
        cleaned_types: list[str] = []
        for item in raw_types:
            if item not in {"A", "AAAA"}:
                raise ParameterValidationError("Only A and AAAA record types are permitted.")
            if item not in cleaned_types:
                cleaned_types.append(item)
        return {"hostname": host, "record_types": cleaned_types}

    if cap == "diagnostic.tls_certificate_inspect":
        if set(raw_parameters.keys()) - {"hostname", "port"}:
            raise ParameterValidationError("Unexpected parameter keys for tls_certificate_inspect.")
        host = _validate_hostname(raw_parameters.get("hostname"))
        port = raw_parameters.get("port", 443)
        if not isinstance(port, int) or isinstance(port, bool) or port not in _ALLOWED_TLS_PORTS:
            raise ParameterValidationError("port must be 443 or 8443.")
        _validate_target_policy(host, port, target_policy)
        return {"hostname": host, "port": port}

    if cap == "diagnostic.log_pattern_analysis":
        if set(raw_parameters.keys()) - {"log_excerpt", "rule_set"}:
            raise ParameterValidationError("Unexpected parameter keys for log_pattern_analysis.")
        excerpt = raw_parameters.get("log_excerpt")
        if not isinstance(excerpt, str) or not (1 <= len(excerpt) <= 16_384):
            raise ParameterValidationError("log_excerpt must be 1..16384 characters.")
        rule_set = raw_parameters.get("rule_set", "all")
        if rule_set not in {"all", "http_errors", "tls_handshake", "auth_failures"}:
            raise ParameterValidationError("Invalid rule_set for log_pattern_analysis.")
        return {"log_excerpt": excerpt, "rule_set": rule_set}

    raise ParameterValidationError(f"Unsupported diagnostic capability: {cap}")
