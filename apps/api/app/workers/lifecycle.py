"""Shared lifecycle, heartbeat tracking, and graceful shutdown for background workers."""

from __future__ import annotations

import logging
import os
import signal
import socket
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.models.operations import WorkerHeartbeat

WORKER_VERSION = "0.1.0"


@dataclass(frozen=True)
class WorkerIdentity:
    """Immutable identity metadata for a running background worker process."""

    worker_name: str
    instance_id: str
    version: str
    host_name: str
    process_id: int

    @classmethod
    def build(cls, worker_name: str, *, instance_id: str | None = None) -> WorkerIdentity:
        host = socket.gethostname()[:128] or "unknown-host"
        resolved_id = instance_id or f"{host}-{uuid.uuid4().hex[:8]}"
        return cls(
            worker_name=worker_name,
            instance_id=resolved_id[:128],
            version=WORKER_VERSION,
            host_name=host,
            process_id=os.getpid(),
        )


def classify_worker_error(exc: Exception) -> str:
    """Return a safe, non-sensitive error classification code for logs and heartbeats."""
    if isinstance(exc, (OperationalError, InterfaceError)):
        return "database_transient"
    if isinstance(exc, SQLAlchemyError):
        return "database_error"
    if isinstance(exc, TimeoutError):
        return "timeout_error"
    if isinstance(exc, RuntimeError):
        return "runtime_error"
    return type(exc).__name__[:64]


def record_worker_heartbeat(
    session_factory: sessionmaker[Session],
    *,
    identity: WorkerIdentity,
    status: str,
    poll_interval_seconds: int,
    batch_size: int,
    started_at: datetime,
    succeeded: bool | None = None,
    error_code: str | None = None,
    stats: dict[str, Any] | None = None,
    logger: logging.Logger | None = None,
) -> bool:
    """Upsert worker heartbeat row in an isolated session; never crash the worker loop."""
    now = datetime.now(UTC)
    try:
        with session_factory() as session:
            row = session.get(WorkerHeartbeat, identity.worker_name)
            if row is None:
                row = WorkerHeartbeat(
                    worker_name=identity.worker_name,
                    worker_instance_id=identity.instance_id,
                    worker_version=identity.version,
                    status=status,
                    host_name=identity.host_name,
                    process_id=identity.process_id,
                    poll_interval_seconds=poll_interval_seconds,
                    batch_size=batch_size,
                    last_started_at=started_at,
                    last_heartbeat_at=now,
                    consecutive_failures=0,
                )
                session.add(row)
            else:
                row.worker_instance_id = identity.instance_id
                row.worker_version = identity.version
                row.status = status
                row.host_name = identity.host_name
                row.process_id = identity.process_id
                row.poll_interval_seconds = poll_interval_seconds
                row.batch_size = batch_size
                row.last_started_at = started_at
                row.last_heartbeat_at = now
                row.updated_at = now

            if succeeded is True:
                row.last_success_at = now
                row.consecutive_failures = 0
                row.last_error_code = None
                if stats is not None:
                    row.last_stats_json = dict(stats)
            elif succeeded is False:
                row.last_failure_at = now
                row.consecutive_failures = (row.consecutive_failures or 0) + 1
                row.last_error_code = (error_code or "unknown_error")[:64]

            session.commit()
        return True
    except SQLAlchemyError as exc:
        if logger is not None:
            logger.warning(
                "Failed to persist worker heartbeat",
                extra={
                    "worker_name": identity.worker_name,
                    "error_code": classify_worker_error(exc),
                },
            )
        return False


class WorkerLoopRunner:
    """Coordinates non-overlapping cycles, signal handling, heartbeats, and graceful shutdown."""

    def __init__(
        self,
        *,
        identity: WorkerIdentity,
        session_factory: sessionmaker[Session],
        poll_interval_seconds: int,
        batch_size: int,
        shutdown_grace_seconds: int,
        stop_event: threading.Event,
        logger: logging.Logger,
    ) -> None:
        self.identity = identity
        self.session_factory = session_factory
        self.poll_interval_seconds = max(1, poll_interval_seconds)
        self.batch_size = max(1, batch_size)
        self.shutdown_grace_seconds = max(1, shutdown_grace_seconds)
        self.stop_event = stop_event
        self.logger = logger
        self.started_at = datetime.now(UTC)
        self._execution_lock = threading.Lock()
        self._cycle_done = threading.Event()
        self._cycle_done.set()

    def execute_non_overlapping(
        self,
        cycle_fn: Callable[[], dict[str, int]],
        *,
        record_heartbeat: bool = True,
    ) -> dict[str, int]:
        """Run a single cycle while preventing overlapping execution in the same process."""
        if not self._execution_lock.acquire(blocking=False):
            self.logger.warning(
                "Skipping overlapping worker cycle",
                extra={"worker_name": self.identity.worker_name},
            )
            return {"skipped_overlap": 1}

        self._cycle_done.clear()
        try:
            stats = cycle_fn()
            if record_heartbeat:
                record_worker_heartbeat(
                    self.session_factory,
                    identity=self.identity,
                    status="running",
                    poll_interval_seconds=self.poll_interval_seconds,
                    batch_size=self.batch_size,
                    started_at=self.started_at,
                    succeeded=True,
                    stats=stats,
                    logger=self.logger,
                )
            return stats
        except Exception as exc:
            error_code = classify_worker_error(exc)
            if record_heartbeat:
                record_worker_heartbeat(
                    self.session_factory,
                    identity=self.identity,
                    status="degraded",
                    poll_interval_seconds=self.poll_interval_seconds,
                    batch_size=self.batch_size,
                    started_at=self.started_at,
                    succeeded=False,
                    error_code=error_code,
                    logger=self.logger,
                )
            raise
        finally:
            self._cycle_done.set()
            self._execution_lock.release()

    def install_signal_handlers(self) -> None:
        """Install SIGINT/SIGTERM handlers on the main thread for graceful shutdown."""
        if threading.current_thread() is not threading.main_thread():
            return

        def _handle_stop(signum: int, _frame: object) -> None:
            self.logger.info(
                "Shutdown signal received; initiating graceful worker stop",
                extra={"worker_name": self.identity.worker_name, "signal": signum},
            )
            self.stop_event.set()

        signal.signal(signal.SIGINT, _handle_stop)
        if hasattr(signal, "SIGTERM"):
            signal.signal(signal.SIGTERM, _handle_stop)

    def run_loop(
        self,
        cycle_fn: Callable[[], dict[str, int]],
        *,
        max_cycles: int | None = None,
    ) -> int:
        """Execute bounded polling loop with structured startup/shutdown and transient recovery."""
        self.started_at = datetime.now(UTC)
        self.install_signal_handlers()
        self.logger.info(
            "Worker starting",
            extra={
                "worker_name": self.identity.worker_name,
                "worker_instance_id": self.identity.instance_id,
                "worker_version": self.identity.version,
                "poll_interval_seconds": self.poll_interval_seconds,
                "batch_size": self.batch_size,
                "shutdown_grace_seconds": self.shutdown_grace_seconds,
            },
        )
        record_worker_heartbeat(
            self.session_factory,
            identity=self.identity,
            status="starting",
            poll_interval_seconds=self.poll_interval_seconds,
            batch_size=self.batch_size,
            started_at=self.started_at,
            logger=self.logger,
        )

        cycles = 0
        try:
            while not self.stop_event.is_set():
                try:
                    self.execute_non_overlapping(cycle_fn, record_heartbeat=True)
                except SQLAlchemyError as exc:
                    self.logger.warning(
                        "Transient database error during worker cycle; continuing",
                        extra={
                            "worker_name": self.identity.worker_name,
                            "error_code": classify_worker_error(exc),
                        },
                    )
                except Exception as exc:  # pragma: no cover - defensive resilience
                    self.logger.exception(
                        "Unexpected worker cycle failure",
                        extra={
                            "worker_name": self.identity.worker_name,
                            "error_code": classify_worker_error(exc),
                        },
                    )

                cycles += 1
                if max_cycles is not None and cycles >= max_cycles:
                    break
                self.stop_event.wait(timeout=self.poll_interval_seconds)
        finally:
            record_worker_heartbeat(
                self.session_factory,
                identity=self.identity,
                status="stopping",
                poll_interval_seconds=self.poll_interval_seconds,
                batch_size=self.batch_size,
                started_at=self.started_at,
                logger=self.logger,
            )
            self._cycle_done.wait(timeout=self.shutdown_grace_seconds)
            record_worker_heartbeat(
                self.session_factory,
                identity=self.identity,
                status="stopped",
                poll_interval_seconds=self.poll_interval_seconds,
                batch_size=self.batch_size,
                started_at=self.started_at,
                logger=self.logger,
            )
            self.logger.info(
                "Worker stopped cleanly",
                extra={
                    "worker_name": self.identity.worker_name,
                    "worker_instance_id": self.identity.instance_id,
                    "cycles_completed": cycles,
                },
            )
        return 0
