"""Background polling and heartbeat runtime with single-instance lock, backoff, and shutdown."""

from __future__ import annotations

import json
import logging
import os
import random
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from nexttrace_agent.capabilities import UnsupportedCapabilityError
from nexttrace_agent.config import AgentConfig
from nexttrace_agent.execution.dispatcher import JobDispatcher
from nexttrace_agent.execution.runner import run_and_report_job
from nexttrace_agent.heartbeat import send_heartbeat
from nexttrace_agent.identity import load_identity
from nexttrace_agent.logging import redact_secrets
from nexttrace_agent.platform.credentials import CredentialStore
from nexttrace_agent.platform.instance_lock import AgentInstanceCoordinator
from nexttrace_agent.platform.permissions import (
    restrict_directory_permissions,
    restrict_file_permissions,
)
from nexttrace_agent.protocol import (
    ProtocolValidationError,
    handle_validated_job,
    parse_and_validate_job_envelope,
)
from nexttrace_agent.transport import (
    AgentHttpTransport,
    TransportError,
    UnauthorizedDeviceError,
)


class AgentNotEnrolledError(RuntimeError):
    """Raised when `run` is invoked without local enrollment state."""


def compute_reconnect_delay_seconds(
    consecutive_failures: int,
    *,
    base_seconds: float = 5.0,
    max_seconds: float = 120.0,
    jitter_ratio: float = 0.2,
    rng: Callable[[float, float], float] = random.uniform,
) -> float:
    """Compute bounded exponential reconnect backoff with jitter (never busy-loops)."""
    step = max(0, min(consecutive_failures - 1, 10))
    raw_delay = min(max_seconds, max(1.0, base_seconds * (2**step)))
    if jitter_ratio <= 0:
        return float(round(raw_delay, 2))
    jitter = float(rng(-jitter_ratio * raw_delay, jitter_ratio * raw_delay))
    return float(round(max(1.0, min(max_seconds, raw_delay + jitter)), 2))


def load_runtime_state(state_dir: Path) -> dict[str, Any] | None:
    """Read persisted non-secret runtime operational state if available."""
    state_path = state_dir / "runtime_state.json"
    if not state_path.is_file():
        return None
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _write_runtime_state(path: Path, payload: dict[str, Any]) -> None:
    restrict_directory_permissions(path.parent)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    restrict_file_permissions(tmp_path)
    tmp_path.replace(path)
    restrict_file_permissions(path)


class AgentRuntime:
    """Manages periodic heartbeats and safe job polling until stopped."""

    def __init__(
        self,
        config: AgentConfig,
        *,
        transport: AgentHttpTransport | None = None,
        credential_store: CredentialStore | None = None,
        dispatcher: JobDispatcher | None = None,
        logger: logging.Logger | None = None,
        stop_event: threading.Event | None = None,
    ) -> None:
        self._config = config
        self._transport = transport or AgentHttpTransport(config)
        self._store = credential_store or CredentialStore(config.credential_path)
        self._logger = logger or logging.getLogger("nexttrace_agent")
        self._dispatcher = dispatcher or JobDispatcher(logger=self._logger)
        self._external_stop_event = stop_event is not None
        self._stop_event = stop_event or threading.Event()
        self._coordinator: AgentInstanceCoordinator | None = None

    def request_stop(self) -> None:
        """Signal the runtime loop to exit cleanly."""
        self._stop_event.set()
        if self._coordinator is not None:
            self._coordinator.request_stop()

    def run_once(self, bearer_token: str) -> int:
        """Execute one heartbeat + job poll cycle. Returns suggested sleep seconds."""
        ack = send_heartbeat(self._transport, bearer_token=bearer_token)
        self._logger.info(
            "Heartbeat acknowledged for device %s (status=%s).",
            ack.device_id,
            ack.status,
        )

        job_resp = self._transport.request_json(
            "GET",
            "/api/v1/agent/jobs/next",
            bearer_token=bearer_token,
            retryable=True,
        )
        try:
            envelope = parse_and_validate_job_envelope(job_resp.data)
        except (ProtocolValidationError, UnsupportedCapabilityError) as exc:
            self._logger.warning("Rejected invalid or disallowed job envelope: %s", exc)
            return min(ack.heartbeat_interval_seconds, self._config.poll_interval_seconds)

        if envelope is not None:
            if envelope.capability.startswith("diagnostic."):
                run_and_report_job(
                    envelope,
                    dispatcher=self._dispatcher,
                    transport=self._transport,
                    bearer_token=bearer_token,
                    logger=self._logger,
                )
            else:
                outcome = handle_validated_job(envelope)
                self._logger.info(
                    "Validated job %s (%s): %s",
                    envelope.job_id,
                    envelope.capability,
                    outcome["reason"],
                )
        return min(ack.heartbeat_interval_seconds, self._config.poll_interval_seconds)

    def _persist_status(
        self,
        *,
        state: str,
        device_id: str,
        started_at: str,
        last_heartbeat_ok_at: str | None,
        consecutive_failures: int,
        last_error: str | None = None,
        next_retry_at: str | None = None,
    ) -> None:
        safe_error = redact_secrets(last_error)[:200] if last_error else None
        payload: dict[str, Any] = {
            "state": state,
            "device_id": device_id,
            "api_base_url": self._config.api_base_url,
            "pid": os.getpid(),
            "started_at": started_at,
            "updated_at": datetime.now(UTC).isoformat(),
            "last_heartbeat_ok_at": last_heartbeat_ok_at,
            "consecutive_failures": consecutive_failures,
            "last_error": safe_error,
            "next_retry_at": next_retry_at,
        }
        try:
            _write_runtime_state(self._config.runtime_state_path, payload)
        except OSError as exc:
            self._logger.warning("Failed to update runtime_state.json: %s", exc)

    def run_forever(
        self,
        *,
        max_cycles: int | None = None,
        install_signal_handlers: bool = True,
        enforce_single_instance: bool = True,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> int:
        """Run the agent loop until stopped or revoked. Returns 0 cleanly, 2 on revocation."""
        identity = load_identity(self._config.identity_path)
        token = self._store.load_token()
        if identity is None or token is None:
            raise AgentNotEnrolledError(
                "Agent is not enrolled. Run `nexttrace-agent enroll` first."
            )

        coordinator: AgentInstanceCoordinator | None = None
        if enforce_single_instance:
            coordinator = AgentInstanceCoordinator(self._config.state_dir)
            coordinator.acquire()
            self._coordinator = coordinator

        started_at = datetime.now(UTC).isoformat()
        last_heartbeat_ok_at: str | None = None
        consecutive_failures = 0

        if (
            install_signal_handlers
            and coordinator is not None
            and threading.current_thread() is threading.main_thread()
        ):
            def _on_stop() -> None:
                self._logger.info("Shutdown signal received; stopping agent runtime.")
                self._stop_event.set()

            coordinator.install_signal_handlers(on_stop=_on_stop)

        self._logger.info(
            "NextTrace diagnostic agent runner starting (device=%s, pid=%d).",
            identity.device_id,
            os.getpid(),
        )
        self._persist_status(
            state="starting",
            device_id=identity.device_id,
            started_at=started_at,
            last_heartbeat_ok_at=last_heartbeat_ok_at,
            consecutive_failures=consecutive_failures,
        )

        cycles = 0
        exit_code = 0
        try:
            while not self._stop_event.is_set() and not (
                coordinator is not None and coordinator.stop_requested
            ):
                # Reload token in case rotate-token updated DPAPI credential on disk
                latest_token = self._store.load_token() or token
                cycle_started = monotonic()
                try:
                    sleep_seconds = float(self.run_once(latest_token))
                    if consecutive_failures > 0:
                        self._logger.info(
                            "Reconnected to NextTrace API after %d transient failure(s).",
                            consecutive_failures,
                        )
                    consecutive_failures = 0
                    last_heartbeat_ok_at = datetime.now(UTC).isoformat()
                    self._persist_status(
                        state="online",
                        device_id=identity.device_id,
                        started_at=started_at,
                        last_heartbeat_ok_at=last_heartbeat_ok_at,
                        consecutive_failures=0,
                    )
                except UnauthorizedDeviceError as exc:
                    self._logger.error("Device credential rejected or revoked: %s", exc)
                    self._persist_status(
                        state="revoked",
                        device_id=identity.device_id,
                        started_at=started_at,
                        last_heartbeat_ok_at=last_heartbeat_ok_at,
                        consecutive_failures=consecutive_failures,
                        last_error=str(exc),
                    )
                    exit_code = 2
                    break
                except TransportError as exc:
                    consecutive_failures += 1
                    sleep_seconds = compute_reconnect_delay_seconds(
                        consecutive_failures,
                        base_seconds=max(2.0, float(self._config.poll_interval_seconds) / 3.0),
                        max_seconds=max(30.0, float(self._config.poll_interval_seconds) * 8.0),
                    )
                    next_retry = (datetime.now(UTC) + timedelta(seconds=sleep_seconds)).isoformat()
                    self._logger.warning(
                        "Connection error (failure #%d); retrying in %.1fs: %s",
                        consecutive_failures,
                        sleep_seconds,
                        exc,
                    )
                    self._persist_status(
                        state="reconnecting",
                        device_id=identity.device_id,
                        started_at=started_at,
                        last_heartbeat_ok_at=last_heartbeat_ok_at,
                        consecutive_failures=consecutive_failures,
                        last_error=str(exc),
                        next_retry_at=next_retry,
                    )

                cycles += 1
                if max_cycles is not None and cycles >= max_cycles:
                    break

                elapsed = max(0.0, monotonic() - cycle_started)
                wait_for = max(0.1, sleep_seconds - elapsed)
                if coordinator is not None and not self._external_stop_event:
                    coordinator.wait_for_stop(wait_for)
                else:
                    self._stop_event.wait(timeout=wait_for)
            else:
                self._persist_status(
                    state="stopped",
                    device_id=identity.device_id,
                    started_at=started_at,
                    last_heartbeat_ok_at=last_heartbeat_ok_at,
                    consecutive_failures=consecutive_failures,
                )
            if exit_code == 0 and (
                self._stop_event.is_set()
                or (coordinator is not None and coordinator.stop_requested)
            ):
                self._persist_status(
                    state="stopped",
                    device_id=identity.device_id,
                    started_at=started_at,
                    last_heartbeat_ok_at=last_heartbeat_ok_at,
                    consecutive_failures=consecutive_failures,
                )
            return exit_code
        finally:
            self._coordinator = None
            if coordinator is not None:
                coordinator.release()
