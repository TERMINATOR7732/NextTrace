"""Bounded A/AAAA DNS lookup diagnostic (M07)."""

from __future__ import annotations

import socket
from typing import Any


def run_dns_lookup(
    *,
    hostname: str,
    record_types: list[str] | None = None,
) -> dict[str, Any]:
    """Resolve bounded A and AAAA records for one validated hostname."""
    wanted = set(record_types or ["A", "AAAA"])
    a_records: list[str] = []
    aaaa_records: list[str] = []

    if "A" in wanted:
        try:
            for info in socket.getaddrinfo(hostname, None, socket.AF_INET, socket.SOCK_STREAM):
                addr = str(info[4][0])
                if addr not in a_records:
                    a_records.append(addr)
        except socket.gaierror:
            pass

    if "AAAA" in wanted:
        try:
            for info in socket.getaddrinfo(hostname, None, socket.AF_INET6, socket.SOCK_STREAM):
                addr = str(info[4][0])
                if addr not in aaaa_records:
                    aaaa_records.append(addr)
        except socket.gaierror:
            pass

    return {
        "hostname": hostname,
        "a_records": a_records[:16],
        "aaaa_records": aaaa_records[:16],
        "total_records": len(a_records[:16]) + len(aaaa_records[:16]),
    }
