"""Database-backed SLA and escalation polling worker for NextTrace."""

from __future__ import annotations

import argparse
import logging
import signal
import threading
import uuid

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.logging import set_correlation_id
from app.database.session import get_session_factory
from app.services.sla_engine import evaluate_sla_and_escalations_batch

logger = logging.getLogger("app.workers.sla_scheduler")


class SlaSchedulerWorker:
    """Bounded, recoverable database polling worker for SLA breaches and escalations."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        batch_size: int = 100,
        poll_interval_seconds: int = 30,
        stop_event: threading.Event | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._batch_size = batch_size
        self._poll_interval_seconds = poll_interval_seconds
        self._stop_event = stop_event or threading.Event()

    def request_stop(self) -> None:
        self._stop_event.set()

    def run_once(self) -> dict[str, int]:
        """Run one bounded SLA & escalation evaluation pass."""
        set_correlation_id(f"sla-worker-{uuid.uuid4().hex[:12]}")
        with self._session_factory() as session:
            stats = evaluate_sla_and_escalations_batch(
                session, batch_size=self._batch_size
            )
        logger.info(
            "SLA evaluation pass complete",
            extra=stats,
        )
        return stats

    def run_forever(self, *, max_cycles: int | None = None) -> int:
        """Poll until stopped via signal or stop_event."""
        if threading.current_thread() is threading.main_thread():
            def _stop(_signum: int, _frame: object) -> None:
                logger.info("Shutdown signal received; stopping SLA scheduler worker.")
                self.request_stop()

            signal.signal(signal.SIGINT, _stop)
            if hasattr(signal, "SIGTERM"):
                signal.signal(signal.SIGTERM, _stop)

        cycles = 0
        while not self._stop_event.is_set():
            try:
                self.run_once()
            except Exception as exc:  # pragma: no cover - defensive worker resilience
                logger.exception("SLA worker cycle failed: %s", exc)
            cycles += 1
            if max_cycles is not None and cycles >= max_cycles:
                return 0
            self._stop_event.wait(timeout=self._poll_interval_seconds)
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NextTrace SLA & escalation scheduler worker.")
    parser.add_argument("--once", action="store_true", help="Run a single evaluation batch.")
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--interval-seconds", type=int, default=30)
    args = parser.parse_args(argv)

    settings = get_settings()
    factory = get_session_factory(settings)
    if factory is None:
        raise RuntimeError("Database URL is not configured for SLA scheduler worker.")
    worker = SlaSchedulerWorker(
        factory,
        batch_size=args.batch_size,
        poll_interval_seconds=args.interval_seconds,
    )
    if args.once:
        worker.run_once()
        return 0
    return worker.run_forever()


if __name__ == "__main__":
    raise SystemExit(main())
