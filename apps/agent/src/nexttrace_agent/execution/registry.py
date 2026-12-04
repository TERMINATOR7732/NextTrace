"""Local capability allowlist and immutable container digest policy (M07)."""

from __future__ import annotations

import re

from nexttrace_agent.execution.models import DiagnosticToolSpec

# Pinned immutable SHA-256 container image digest allowlist (never use `:latest` or mutable tags).
APPROVED_DIAGNOSTIC_IMAGE_DIGEST = (
    "sha256:8f4f3c2d9a1e6b5c4d3e2f1a0b9c8d7e6f5a4b3c2d1e0f9a8b7c6d5e4f3a2b1c"
)
APPROVED_DIAGNOSTIC_IMAGE_REF = (
    f"ghcr.io/terminator7732/nexttrace-diagnostic-runner@{APPROVED_DIAGNOSTIC_IMAGE_DIGEST}"
)

APPROVED_IMAGE_DIGESTS: frozenset[str] = frozenset({APPROVED_DIAGNOSTIC_IMAGE_DIGEST})

_SHA256_DIGEST_RE = re.compile(r"^sha256:[a-f0-9]{64}$")

DIAGNOSTIC_TOOL_REGISTRY: dict[str, DiagnosticToolSpec] = {
    "diagnostic.http_health_check": DiagnosticToolSpec(
        capability_id="diagnostic.http_health_check",
        version="1.0.0",
        name="HTTPS Endpoint Health Check",
        description="Checks one approved HTTPS endpoint (GET/HEAD) and reports status and timing.",
        timeout_seconds=10,
        output_limit_bytes=32_768,
        requires_sandbox=True,
        requires_network=True,
        fixed_entrypoint=(
            "python",
            "-m",
            "nexttrace_agent.diagnostics.entrypoint",
            "diagnostic.http_health_check",
        ),
        risk_classification="low",
    ),
    "diagnostic.dns_lookup": DiagnosticToolSpec(
        capability_id="diagnostic.dns_lookup",
        version="1.0.0",
        name="DNS Record Lookup",
        description="Resolves bounded A/AAAA DNS records for one validated hostname.",
        timeout_seconds=5,
        output_limit_bytes=16_384,
        requires_sandbox=True,
        requires_network=True,
        fixed_entrypoint=(
            "python",
            "-m",
            "nexttrace_agent.diagnostics.entrypoint",
            "diagnostic.dns_lookup",
        ),
        risk_classification="low",
    ),
    "diagnostic.tls_certificate_inspect": DiagnosticToolSpec(
        capability_id="diagnostic.tls_certificate_inspect",
        version="1.0.0",
        name="TLS Certificate Inspection",
        description="Inspects the X.509 certificate metadata for one approved HTTPS host.",
        timeout_seconds=10,
        output_limit_bytes=16_384,
        requires_sandbox=True,
        requires_network=True,
        fixed_entrypoint=(
            "python",
            "-m",
            "nexttrace_agent.diagnostics.entrypoint",
            "diagnostic.tls_certificate_inspect",
        ),
        risk_classification="low",
    ),
    "diagnostic.log_pattern_analysis": DiagnosticToolSpec(
        capability_id="diagnostic.log_pattern_analysis",
        version="1.0.0",
        name="Log Pattern Analysis",
        description="Analyzes a supplied log excerpt offline using predefined, redacted rules.",
        timeout_seconds=5,
        output_limit_bytes=32_768,
        requires_sandbox=True,
        requires_network=False,
        fixed_entrypoint=(
            "python",
            "-m",
            "nexttrace_agent.diagnostics.entrypoint",
            "diagnostic.log_pattern_analysis",
        ),
        risk_classification="low",
    ),
}


def is_approved_image_ref(image_ref: str) -> bool:
    """Verify the image reference is pinned by an allowlisted immutable sha256 digest."""
    if "@" not in image_ref:
        return False
    _, digest = image_ref.rsplit("@", 1)
    if not _SHA256_DIGEST_RE.match(digest):
        return False
    return digest in APPROVED_IMAGE_DIGESTS
