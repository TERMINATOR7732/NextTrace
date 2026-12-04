"""HTTPS endpoint health check diagnostic with DNS-rebinding and redirect protection."""

from __future__ import annotations

import socket
import ssl
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlparse

from nexttrace_agent.execution.validator import is_public_ip


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        raise urllib.error.HTTPError(
            newurl,
            code,
            f"Redirect blocked by diagnostic policy ({code})",
            headers,
            fp,
        )


def resolve_and_verify_public_target(
    hostname: str,
    port: int,
    *,
    allow_private: bool = False,
) -> list[str]:
    """Resolve hostname and verify all returned IPs are public unless explicitly allowed."""
    infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        ip_str = str(info[4][0])
        if not allow_private and not is_public_ip(ip_str):
            raise ValueError(
                f"DNS resolution for '{hostname}' returned non-public IP '{ip_str}'."
            )
        if ip_str not in ips:
            ips.append(ip_str)
    if not ips:
        raise ValueError(f"DNS resolution for '{hostname}' returned no addresses.")
    return ips


def run_http_health_check(
    *,
    url: str,
    method: str = "HEAD",
    timeout_seconds: float = 8.0,
    allow_private: bool = False,
) -> dict[str, Any]:
    """Perform a single bounded HTTPS GET/HEAD health check without storing response body."""
    parsed = urlparse(url)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValueError("Only HTTPS URLs with a hostname are permitted.")
    if method not in {"GET", "HEAD"}:
        raise ValueError("Only GET and HEAD methods are permitted.")

    port = parsed.port or 443
    resolved_ips = resolve_and_verify_public_target(
        parsed.hostname, port, allow_private=allow_private
    )

    ssl_ctx = ssl.create_default_context()
    ssl_ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ssl_ctx.check_hostname = True
    ssl_ctx.verify_mode = ssl.CERT_REQUIRED

    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ssl_ctx),
        _NoRedirectHandler(),
    )
    req = urllib.request.Request(
        url=url,
        method=method,
        headers={"User-Agent": "NextTrace-Diagnostic/1.0", "Accept": "*/*"},
    )

    started = time.monotonic()
    try:
        with opener.open(req, timeout=timeout_seconds) as resp:
            _ = resp.read(4096)  # Read bounded sample only; never store response body
            elapsed_ms = int((time.monotonic() - started) * 1000)
            return {
                "url": url,
                "method": method,
                "resolved_ips": resolved_ips[:4],
                "status_code": int(resp.status),
                "tls_verified": True,
                "duration_ms": elapsed_ms,
                "redirect_blocked": False,
            }
    except urllib.error.HTTPError as exc:
        elapsed_ms = int((time.monotonic() - started) * 1000)
        return {
            "url": url,
            "method": method,
            "resolved_ips": resolved_ips[:4],
            "status_code": int(exc.code),
            "tls_verified": True,
            "duration_ms": elapsed_ms,
            "redirect_blocked": 300 <= int(exc.code) < 400,
        }
