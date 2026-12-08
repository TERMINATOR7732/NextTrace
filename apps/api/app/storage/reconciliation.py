"""Read-only storage reconciliation dry-run report and CLI for M11/M14."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import asdict, dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import dispose_engine, get_session_factory
from app.models.attachment import FileAttachment
from app.storage.local import LocalFilesystemStorageProvider


@dataclass(frozen=True)
class StorageReconciliationReport:
    """Dry-run reconciliation summary without mutating DB rows or files."""

    provider: str
    dry_run: bool
    total_active_db_records: int
    total_local_objects: int
    missing_objects: list[str]
    orphaned_objects: list[str]
    checksum_mismatches: list[str]
    stale_temp_files: int

    @property
    def is_clean(self) -> bool:
        return (
            not self.missing_objects
            and not self.orphaned_objects
            and not self.checksum_mismatches
        )


def reconcile_local_storage_dry_run(
    session: Session,
    storage: LocalFilesystemStorageProvider,
    *,
    verify_checksums: bool = False,
    stale_temp_max_age_seconds: int = 3600,
) -> StorageReconciliationReport:
    """Compare active local FileAttachment rows against disk objects in read-only mode."""
    active_rows = list(
        session.scalars(
            select(FileAttachment).where(
                FileAttachment.storage_provider == "local",
                FileAttachment.deleted_at.is_(None),
            )
        ).all()
    )
    expected_by_key = {row.object_key: row for row in active_rows}
    disk_keys = set(storage.list_object_keys())

    missing_objects = sorted(key for key in expected_by_key if key not in disk_keys)
    orphaned_objects = sorted(key for key in disk_keys if key not in expected_by_key)

    checksum_mismatches: list[str] = []
    if verify_checksums:
        for key, row in sorted(expected_by_key.items()):
            if key not in disk_keys:
                continue
            hasher = hashlib.sha256()
            for chunk in storage.open_stream(key):
                hasher.update(chunk)
            if hasher.hexdigest() != row.sha256_checksum:
                checksum_mismatches.append(key)

    stale_temp_files = storage.count_stale_temp_files(
        max_age_seconds=stale_temp_max_age_seconds
    )

    return StorageReconciliationReport(
        provider=storage.provider_name,
        dry_run=True,
        total_active_db_records=len(active_rows),
        total_local_objects=len(disk_keys),
        missing_objects=missing_objects,
        orphaned_objects=orphaned_objects,
        checksum_mismatches=checksum_mismatches,
        stale_temp_files=stale_temp_files,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="NextTrace attachment storage dry-run reconciliation (read-only)."
    )
    parser.add_argument(
        "--verify-checksums",
        action="store_true",
        help="Verify SHA-256 digests of stored objects against database metadata.",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    if settings.attachment_storage_provider != "local":
        print(
            "Local storage reconciliation skipped: ATTACHMENT_STORAGE_PROVIDER is not 'local'.",
            file=sys.stderr,
        )
        return 2

    factory = get_session_factory(settings)
    if factory is None:
        print("FATAL: DATABASE_URL is not configured.", file=sys.stderr)
        return 2

    storage = LocalFilesystemStorageProvider(settings.attachment_local_root)
    try:
        with factory() as session:
            report = reconcile_local_storage_dry_run(
                session,
                storage,
                verify_checksums=args.verify_checksums,
            )
        print(json.dumps(asdict(report), indent=2))
        return 0 if report.is_clean else 1
    finally:
        dispose_engine()


if __name__ == "__main__":
    raise SystemExit(main())
