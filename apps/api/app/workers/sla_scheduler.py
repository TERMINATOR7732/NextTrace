"""Database-backed SLA and escalation polling worker for NextTrace."""

from __future__ import annotations

import argparse
import logging
import sys
import threading
import uuid

from pydantic import ValidationError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, set_correlation_id
from app.database.session import dispose_engine, get_session_factory
from app.services.sla_engine import evaluate_sla_and_escalations_batch
from app.workers.lifecycle import WorkerIdentity, WorkerLoopRunner, classify_worker_error

logger = logging.getLogger("app.workers.sla_scheduler")
EXIT_CONFIG_ERROR = 2


class SlaSchedulerWorker:
    """Bounded, recoverable database polling worker for SLA breaches and escalations."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        settings: Settings | None = None,
        batch_size: int | None = None,
        poll_interval_seconds: int | None = None,
        worker_id: str | None = None,
        stop_event: threading.Event | None = None,
        shutdown_grace_seconds: int | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings or get_settings()
        self._batch_size = batch_size or self._settings.sla_worker_batch_size
        self._poll_interval_seconds = (
            poll_interval_seconds or self._settings.sla_worker_poll_interval_seconds
        )
        self._identity = WorkerIdentity.build("sla_scheduler", instance_id=worker_id)
        self._stop_event = stop_event or threading.Event()
        self._runner = WorkerLoopRunner(
            identity=self._identity,
            session_factory=self._session_factory,
            poll_interval_seconds=self._poll_interval_seconds,
            batch_size=self._batch_size,
            shutdown_grace_seconds=(
                shutdown_grace_seconds or self._settings.worker_shutdown_grace_seconds
            ),
            stop_event=self._stop_event,
            logger=logger,
        )

    @property
    def identity(self) -> WorkerIdentity:
        return self._identity

    def request_stop(self) -> None:
        self._stop_event.set()

    def _run_batch(self) -> dict[str, int]:
        set_correlation_id(f"sla-worker-{uuid.uuid4().hex[:12]}")
        try:
            with self._session_factory() as session:
                stats = evaluate_sla_and_escalations_batch(
                    session, batch_size=self._batch_size
                )
            logger.info("SLA evaluation pass complete", extra=stats)
            return stats
        finally:
            set_correlation_id(None)

    def run_once(self) -> dict[str, int]:
        """Run one bounded SLA & escalation evaluation pass without overlapping."""
        return self._runner.execute_non_overlapping(self._run_batch, record_heartbeat=False)

    def run_forever(self, *, max_cycles: int | None = None) -> int:
        """Poll until stopped via signal or stop_event."""
        return self._runner.run_loop(self._run_batch, max_cycles=max_cycles)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NextTrace SLA & escalation scheduler worker.")
    parser.add_argument("--once", action="store_true", help="Run a single evaluation batch.")
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument("--interval-seconds", type=int, default=None)
    args = parser.parse_args(argv)

    try:
        settings = get_settings()
    except (ValidationError, ValueError) as exc:
        print(f"FATAL: Invalid configuration for SLA scheduler worker: {exc}", file=sys.stderr)
        return EXIT_CONFIG_ERROR

    configure_logging(settings.log_level)
    factory = get_session_factory(settings)
    if factory is None:
        logger.error("Database URL is not configured for SLA scheduler worker")
        return EXIT_CONFIG_ERROR

    worker = SlaSchedulerWorker(
        factory,
        settings=settings,
        batch_size=args.batch_size,
        poll_interval_seconds=args.interval_seconds,
    )
    try:
        if args.once:
            worker.run_once()
            return 0
        return worker.run_forever()
    except Exception as exc:
        logger.error(
            "SLA scheduler worker terminated with fatal error",
            extra={"error_code": classify_worker_error(exc)},
        )
        return 1
    finally:
        dispose_engine()


if __name__ == "__main__":
    raise SystemExit(main())
