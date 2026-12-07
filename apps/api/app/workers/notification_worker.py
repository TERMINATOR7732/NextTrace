"""Database-backed notification outbox delivery worker for NextTrace."""

from __future__ import annotations

import argparse
import logging
import signal
import socket
import threading
import uuid

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.logging import set_correlation_id
from app.database.session import get_session_factory
from app.notifications.outbox import process_outbox_batch

logger = logging.getLogger("app.workers.notification_worker")


class NotificationOutboxWorker:
    """Bounded, lease-safe database polling worker for notification outbox delivery."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        settings: Settings | None = None,
        batch_size: int | None = None,
        poll_interval_seconds: int | None = None,
        lease_seconds: int | None = None,
        worker_id: str | None = None,
        stop_event: threading.Event | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings or get_settings()
        self._batch_size = batch_size or self._settings.notification_worker_batch_size
        self._poll_interval_seconds = (
            poll_interval_seconds or self._settings.notification_worker_poll_interval_seconds
        )
        self._lease_seconds = lease_seconds or self._settings.notification_worker_lease_seconds
        self._worker_id = worker_id or f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
        self._stop_event = stop_event or threading.Event()

    def request_stop(self) -> None:
        self._stop_event.set()

    def run_once(self) -> dict[str, int]:
        """Process one bounded batch of outbox records."""
        set_correlation_id(f"notif-worker-{uuid.uuid4().hex[:12]}")
        with self._session_factory() as session:
            stats = process_outbox_batch(
                session,
                settings=self._settings,
                worker_id=self._worker_id,
                batch_size=self._batch_size,
                lease_seconds=self._lease_seconds,
            )
        logger.info("Notification outbox pass complete", extra=stats)
        return stats

    def run_forever(self, *, max_cycles: int | None = None) -> int:
        """Poll until stopped via SIGINT/SIGTERM or stop_event."""
        if threading.current_thread() is threading.main_thread():
            def _stop(_signum: int, _frame: object) -> None:
                logger.info("Shutdown signal received; stopping notification worker.")
                self.request_stop()

            signal.signal(signal.SIGINT, _stop)
            if hasattr(signal, "SIGTERM"):
                signal.signal(signal.SIGTERM, _stop)

        cycles = 0
        while not self._stop_event.is_set():
            try:
                self.run_once()
            except Exception as exc:  # pragma: no cover - defensive worker resilience
                logger.exception("Notification worker cycle failed: %s", exc)
            cycles += 1
            if max_cycles is not None and cycles >= max_cycles:
                return 0
            self._stop_event.wait(timeout=self._poll_interval_seconds)
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NextTrace notification outbox delivery worker.")
    parser.add_argument("--once", action="store_true", help="Run a single delivery batch.")
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument("--interval-seconds", type=int, default=None)
    parser.add_argument("--lease-seconds", type=int, default=None)
    args = parser.parse_args(argv)

    settings = get_settings()
    factory = get_session_factory(settings)
    if factory is None:
        raise RuntimeError("Database URL is not configured for notification worker.")
    worker = NotificationOutboxWorker(
        factory,
        settings=settings,
        batch_size=args.batch_size,
        poll_interval_seconds=args.interval_seconds,
        lease_seconds=args.lease_seconds,
    )
    if args.once:
        worker.run_once()
        return 0
    return worker.run_forever()


if __name__ == "__main__":
    raise SystemExit(main())
