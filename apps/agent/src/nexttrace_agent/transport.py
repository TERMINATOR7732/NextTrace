"""Outbound-only TLS-verified HTTP JSON transport with bounded retries."""

from __future__ import annotations

import json
import random
import ssl
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from nexttrace_agent import __version__
from nexttrace_agent.config import AgentConfig


class TransportError(RuntimeError):
    """Base error for agent-to-backend HTTP communication."""


class UnauthorizedDeviceError(TransportError):
    """Raised when the backend rejects or revokes the device token (401/403)."""


class UnexpectedServerResponseError(TransportError):
    """Raised when the backend returns malformed or oversized data."""


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject arbitrary HTTP redirects so bearer tokens cannot leak off-origin."""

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
            f"Redirects are disabled for agent transport ({code})",
            headers,
            fp,
        )


@dataclass(frozen=True, slots=True)
class HttpResponse:
    """Parsed JSON response from the NextTrace backend."""

    status_code: int
    data: dict[str, Any]


def build_ssl_context(config: AgentConfig) -> ssl.SSLContext:
    """Create a strict TLS context for outbound backend requests."""
    if config.ca_bundle_path is not None:
        context = ssl.create_default_context(cafile=str(config.ca_bundle_path))
    else:
        context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    return context


class AgentHttpTransport:
    """Stdlib HTTPS JSON client with timeouts, size caps, and bounded retries."""

    def __init__(self, config: AgentConfig) -> None:
        self._config = config
        self._ssl_context = build_ssl_context(config)
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=self._ssl_context),
            _NoRedirectHandler(),
        )

    def request_json(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        bearer_token: str | None = None,
        retryable: bool = True,
    ) -> HttpResponse:
        url = f"{self._config.api_base_url}{path}"
        body_bytes = json.dumps(payload).encode("utf-8") if payload is not None else None

        headers: dict[str, str] = {
            "Accept": "application/json",
            "User-Agent": f"NextTraceAgent/{__version__}",
        }
        if body_bytes is not None:
            headers["Content-Type"] = "application/json"
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"

        attempts = (self._config.max_retries + 1) if retryable else 1
        last_error: Exception | None = None

        for attempt in range(attempts):
            req = urllib.request.Request(url=url, data=body_bytes, headers=headers, method=method)
            try:
                with self._opener.open(req, timeout=self._config.request_timeout_seconds) as resp:
                    status = int(resp.status)
                    raw = resp.read(self._config.max_response_bytes + 1)
                    if len(raw) > self._config.max_response_bytes:
                        raise UnexpectedServerResponseError(
                            "Server response exceeded max_response_bytes limit."
                        )
                    return HttpResponse(status_code=status, data=self._decode_json(raw))
            except urllib.error.HTTPError as exc:
                status = int(exc.code)
                if status in (401, 403):
                    raise UnauthorizedDeviceError(
                        f"Device authentication rejected with HTTP {status}."
                    ) from exc
                if 500 <= status < 600 and attempt + 1 < attempts:
                    last_error = exc
                    self._sleep_backoff(attempt)
                    continue
                raise TransportError(f"Backend returned HTTP {status} for {path}.") from exc
            except (urllib.error.URLError, TimeoutError, ssl.SSLError, OSError) as exc:
                last_error = exc
                if attempt + 1 < attempts:
                    self._sleep_backoff(attempt)
                    continue
                raise TransportError(f"Network/TLS request failed for {path}: {exc}") from exc

        raise TransportError(f"Request exhausted retries for {path}: {last_error}")

    def _sleep_backoff(self, attempt: int) -> None:
        base = self._config.backoff_base_seconds * (2**attempt)
        jitter = random.uniform(0.0, max(0.05, self._config.backoff_base_seconds * 0.5))
        time.sleep(base + jitter)

    @staticmethod
    def _decode_json(raw: bytes) -> dict[str, Any]:
        try:
            decoded = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise UnexpectedServerResponseError("Server returned invalid JSON.") from exc
        if not isinstance(decoded, dict):
            raise UnexpectedServerResponseError("Expected JSON object response from server.")
        return decoded
