"""Foreground polling and heartbeat runtime with graceful shutdown."""

from __future__ import annotations

import logging
import signal
import threading
import time
from collections.abc import Callable

from nexttrace_agent.capabilities import UnsupportedCapabilityError
from nexttrace_agent.config import AgentConfig
from nexttrace_agent.execution.dispatcher import JobDispatcher
from nexttrace_agent.execution.runner import run_and_report_job
from nexttrace_agent.heartbeat import send_heartbeat
from nexttrace_agent.identity import load_identity
from nexttrace_agent.platform.credentials import CredentialStore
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
        self._stop_event = stop_event or threading.Event()

    def request_stop(self) -> None:
        """Signal the runtime loop to exit cleanly."""
        self._stop_event.set()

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

    def run_forever(
        self,
        *,
        max_cycles: int | None = None,
        install_signal_handlers: bool = True,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> int:
        """Run the foreground agent loop until stopped or revoked. Returns exit code."""
        identity = load_identity(self._config.identity_path)
        token = self._store.load_token()
        if identity is None or token is None:
            raise AgentNotEnrolledError(
                "Agent is not enrolled. Run `nexttrace-agent enroll` first."
            )

        previous_sigint = None
        previous_sigterm = None
        if install_signal_handlers and threading.current_thread() is threading.main_thread():
            def _handle_signal(_signum: int, _frame: object) -> None:
                self._logger.info("Shutdown signal received; stopping agent runtime.")
                self.request_stop()

            previous_sigint = signal.getsignal(signal.SIGINT)
            signal.signal(signal.SIGINT, _handle_signal)
            if hasattr(signal, "SIGTERM"):
                previous_sigterm = signal.getsignal(signal.SIGTERM)
                signal.signal(signal.SIGTERM, _handle_signal)

        cycles = 0
        try:
            while not self._stop_event.is_set():
                cycle_started = monotonic()
                try:
                    sleep_seconds = self.run_once(token)
                except UnauthorizedDeviceError as exc:
                    self._logger.error("Device credential rejected or revoked: %s", exc)
                    return 2
                except TransportError as exc:
                    self._logger.warning("Transient transport failure during cycle: %s", exc)
                    sleep_seconds = self._config.poll_interval_seconds

                cycles += 1
                if max_cycles is not None and cycles >= max_cycles:
                    return 0

                elapsed = max(0.0, monotonic() - cycle_started)
                wait_for = max(0.1, float(sleep_seconds) - elapsed)
                self._stop_event.wait(timeout=wait_for)
            return 0
        finally:
            if previous_sigint is not None:
                signal.signal(signal.SIGINT, previous_sigint)
            if previous_sigterm is not None and hasattr(signal, "SIGTERM"):
                signal.signal(signal.SIGTERM, previous_sigterm)
