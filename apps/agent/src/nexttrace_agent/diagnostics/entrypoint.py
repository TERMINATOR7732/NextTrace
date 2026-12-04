"""Fixed non-shell container entrypoint for M07 diagnostic tools."""

from __future__ import annotations

import json
import sys
from typing import Any

from nexttrace_agent.diagnostics.dns_lookup import run_dns_lookup
from nexttrace_agent.diagnostics.http_health import run_http_health_check
from nexttrace_agent.diagnostics.log_analyze import run_log_pattern_analysis
from nexttrace_agent.diagnostics.tls_inspect import run_tls_certificate_inspect


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if len(args) != 2:
        sys.stderr.write("Expected <capability_id> <json_params>.\n")
        return 2

    capability_id, raw_params = args[0], args[1]
    params: dict[str, Any] = json.loads(raw_params)
    if not isinstance(params, dict):
        sys.stderr.write("Parameters must be a JSON object.\n")
        return 2

    if capability_id == "diagnostic.http_health_check":
        result = run_http_health_check(
            url=str(params["url"]),
            method=str(params.get("method", "HEAD")),
        )
    elif capability_id == "diagnostic.dns_lookup":
        result = run_dns_lookup(
            hostname=str(params["hostname"]),
            record_types=list(params.get("record_types", ["A", "AAAA"])),
        )
    elif capability_id == "diagnostic.tls_certificate_inspect":
        result = run_tls_certificate_inspect(
            hostname=str(params["hostname"]),
            port=int(params.get("port", 443)),
        )
    elif capability_id == "diagnostic.log_pattern_analysis":
        result = run_log_pattern_analysis(
            log_excerpt=str(params["log_excerpt"]),
            rule_set=str(params.get("rule_set", "all")),
        )
    else:
        sys.stderr.write(f"Unsupported capability: {capability_id}\n")
        return 3

    sys.stdout.write(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
