"""TLS certificate inspection diagnostic (M07)."""

from __future__ import annotations

import socket
import ssl
from datetime import UTC, datetime
from typing import Any

from nexttrace_agent.diagnostics.http_health import resolve_and_verify_public_target


def _flatten_x509_name(name_tuple: Any) -> dict[str, str]:
    result: dict[str, str] = {}
    if not isinstance(name_tuple, tuple):
        return result
    for rdn in name_tuple:
        if isinstance(rdn, tuple):
            for pair in rdn:
                if isinstance(pair, tuple) and len(pair) == 2:
                    result[str(pair[0])] = str(pair[1])
    return result


def run_tls_certificate_inspect(
    *,
    hostname: str,
    port: int = 443,
    timeout_seconds: float = 8.0,
    allow_private: bool = False,
) -> dict[str, Any]:
    """Inspect X.509 certificate metadata for one approved HTTPS host."""
    resolved_ips = resolve_and_verify_public_target(hostname, port, allow_private=allow_private)
    ctx = ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED

    with (
        socket.create_connection((resolved_ips[0], port), timeout=timeout_seconds) as raw_sock,
        ctx.wrap_socket(raw_sock, server_hostname=hostname) as tls_sock,
    ):
        cert = tls_sock.getpeercert()
        tls_version = tls_sock.version()

    not_before_str = str(cert.get("notBefore", "")) if cert else ""
    not_after_str = str(cert.get("notAfter", "")) if cert else ""
    days_remaining: int | None = None
    is_expired = False
    if not_after_str:
        expires_dt = datetime.strptime(not_after_str, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=UTC)
        delta = expires_dt - datetime.now(UTC)
        days_remaining = delta.days
        is_expired = delta.total_seconds() <= 0

    san_list = cert.get("subjectAltName", ()) if cert else ()
    return {
        "hostname": hostname,
        "port": port,
        "resolved_ip": resolved_ips[0],
        "tls_version": tls_version,
        "verified": True,
        "subject": _flatten_x509_name(cert.get("subject") if cert else ()),
        "issuer": _flatten_x509_name(cert.get("issuer") if cert else ()),
        "not_before": not_before_str,
        "not_after": not_after_str,
        "days_remaining": days_remaining,
        "is_expired": is_expired,
        "san_count": len(san_list),
    }
