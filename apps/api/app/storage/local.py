"""Local filesystem attachment storage provider for development and isolated testing."""

from __future__ import annotations

import hashlib
import os
import re
import time
import uuid
from collections.abc import Iterator
from pathlib import Path

from app.storage.base import (
    StorageError,
    StorageLimitExceededError,
    StorageObjectNotFoundError,
    StoredObjectMetadata,
)

_SAFE_KEY_SEGMENT_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$")
_READ_CHUNK_SIZE = 65536


class LocalFilesystemStorageProvider:
    """Stores attachment bytes in an isolated directory outside any public web root."""

    def __init__(self, root_dir: str | Path) -> None:
        self._root = Path(root_dir).resolve()
        self._objects_dir = self._root / "objects"
        self._tmp_dir = self._root / "tmp"
        self._objects_dir.mkdir(parents=True, exist_ok=True)
        self._tmp_dir.mkdir(parents=True, exist_ok=True)
        for directory in (self._root, self._objects_dir, self._tmp_dir):
            if os.name == "posix":
                try:
                    os.chmod(directory, 0o700)
                except OSError:
                    pass

    @property
    def provider_name(self) -> str:
        return "local"

    @property
    def root_dir(self) -> Path:
        return self._root

    def _resolve_safe_object_path(self, object_key: str) -> Path:
        cleaned = object_key.strip().replace("\\", "/")
        if not cleaned or cleaned.startswith("/") or ".." in cleaned.split("/"):
            raise StorageError("Invalid storage object key")

        parts = cleaned.split("/")
        if any(not _SAFE_KEY_SEGMENT_RE.match(part) for part in parts):
            raise StorageError("Storage object key contains disallowed characters")

        candidate = (self._objects_dir / Path(*parts)).resolve()
        if not candidate.is_relative_to(self._objects_dir):
            raise StorageError("Storage path escapes configured root directory")

        # Reject any symlink in parent chain or target.
        current = self._objects_dir
        for part in parts:
            current = current / part
            if current.is_symlink():
                raise StorageError("Symlinks are forbidden inside attachment storage")

        return candidate

    def store_stream(
        self,
        *,
        object_key: str,
        chunks: Iterator[bytes],
        max_bytes: int,
        content_type: str,
    ) -> StoredObjectMetadata:
        del content_type
        target_path = self._resolve_safe_object_path(object_key)
        target_path.parent.mkdir(parents=True, exist_ok=True)

        tmp_path = self._tmp_dir / f".upload-{uuid.uuid4().hex}.tmp"
        hasher = hashlib.sha256()
        total_bytes = 0

        try:
            with tmp_path.open("wb") as handle:
                for chunk in chunks:
                    if not chunk:
                        continue
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise StorageLimitExceededError(
                            f"Upload exceeds maximum allowed size of {max_bytes} bytes"
                        )
                    hasher.update(chunk)
                    handle.write(chunk)
                handle.flush()
                os.fsync(handle.fileno())

            if total_bytes == 0:
                raise StorageError("Empty file uploads are not permitted")

            os.replace(tmp_path, target_path)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

        return StoredObjectMetadata(
            object_key=object_key,
            size_bytes=total_bytes,
            sha256_checksum=hasher.hexdigest(),
            provider_name=self.provider_name,
        )

    def open_stream(self, object_key: str) -> Iterator[bytes]:
        target_path = self._resolve_safe_object_path(object_key)
        if not target_path.exists() or not target_path.is_file():
            raise StorageObjectNotFoundError("Stored attachment object not found")

        def _reader() -> Iterator[bytes]:
            with target_path.open("rb") as handle:
                while True:
                    chunk = handle.read(_READ_CHUNK_SIZE)
                    if not chunk:
                        break
                    yield chunk

        return _reader()

    def delete_object(self, object_key: str) -> None:
        target_path = self._resolve_safe_object_path(object_key)
        target_path.unlink(missing_ok=True)

    def cleanup_stale_temp_files(self, *, max_age_seconds: int = 3600) -> int:
        cutoff = time.time() - max_age_seconds
        removed = 0
        for entry in self._tmp_dir.iterdir():
            if entry.is_symlink():
                entry.unlink(missing_ok=True)
                removed += 1
                continue
            if entry.is_file():
                stat = entry.stat()
                if stat.st_mtime <= cutoff:
                    entry.unlink(missing_ok=True)
                    removed += 1
        return removed

    def check_availability(self) -> tuple[bool, str]:
        """Verify local storage directories exist, contain no symlinks, and are writable."""
        for directory in (self._root, self._objects_dir, self._tmp_dir):
            if directory.is_symlink() or not directory.is_dir():
                return False, "unavailable"
        probe_path = self._tmp_dir / f".health-{uuid.uuid4().hex}.tmp"
        try:
            probe_path.write_bytes(b"ok")
            probe_path.unlink(missing_ok=True)
            return True, "ok"
        except OSError:
            return False, "unavailable"

    def list_object_keys(self) -> list[str]:
        """Return normalized relative object keys currently present in local storage."""
        if not self._objects_dir.exists() or self._objects_dir.is_symlink():
            return []
        keys: list[str] = []
        for entry in self._objects_dir.rglob("*"):
            if entry.is_symlink() or not entry.is_file():
                continue
            rel = entry.relative_to(self._objects_dir).as_posix()
            keys.append(rel)
        return sorted(keys)

    def count_stale_temp_files(self, *, max_age_seconds: int = 3600) -> int:
        """Count stale temporary upload files without modifying disk state."""
        if not self._tmp_dir.exists() or self._tmp_dir.is_symlink():
            return 0
        cutoff = time.time() - max_age_seconds
        stale = 0
        for entry in self._tmp_dir.iterdir():
            if entry.is_symlink():
                stale += 1
            elif entry.is_file() and entry.stat().st_mtime <= cutoff:
                stale += 1
        return stale
