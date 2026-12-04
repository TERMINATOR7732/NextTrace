"""Offline predefined log pattern analysis with deterministic secret redaction."""

from __future__ import annotations

import re
from typing import Any

from nexttrace_agent.logging import redact_secrets

_PREDEFINED_RULES: dict[str, tuple[tuple[str, re.Pattern[str]], ...]] = {
    "http_errors": (
        ("http_5xx", re.compile(r"\b50[0-9]\b")),
        ("http_429", re.compile(r"\b429\b")),
        ("upstream_timeout", re.compile(r"upstream timed out|gateway timeout", re.IGNORECASE)),
    ),
    "tls_handshake": (
        ("tls_verify_failed", re.compile(r"certificate verify failed|x509", re.IGNORECASE)),
        ("tls_handshake_error", re.compile(r"handshake failure|sslv3 alert", re.IGNORECASE)),
    ),
    "auth_failures": (
        ("auth_401_403", re.compile(r"\b(?:401|403)\b|unauthorized|forbidden", re.IGNORECASE)),
        ("token_expired", re.compile(r"token expired|invalid_token", re.IGNORECASE)),
    ),
}


def run_log_pattern_analysis(
    *,
    log_excerpt: str,
    rule_set: str = "all",
) -> dict[str, Any]:
    """Analyze a supplied log excerpt using predefined, non-backtracking rules only."""
    if rule_set == "all":
        selected = [item for group in _PREDEFINED_RULES.values() for item in group]
    elif rule_set in _PREDEFINED_RULES:
        selected = list(_PREDEFINED_RULES[rule_set])
    else:
        raise ValueError(f"Unsupported log pattern rule_set: {rule_set}")

    matches: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    lines = log_excerpt.splitlines()

    for line_num, raw_line in enumerate(lines[:500], start=1):
        for rule_id, pattern in selected:
            if pattern.search(raw_line):
                counts[rule_id] = counts.get(rule_id, 0) + 1
                if len(matches) < 25:
                    snippet = redact_secrets(raw_line.strip())[:200]
                    matches.append(
                        {
                            "line": line_num,
                            "rule_id": rule_id,
                            "redacted_excerpt": snippet,
                        }
                    )

    return {
        "rule_set": rule_set,
        "lines_scanned": min(len(lines), 500),
        "total_matches": sum(counts.values()),
        "rule_counts": counts,
        "sample_matches": matches,
    }
