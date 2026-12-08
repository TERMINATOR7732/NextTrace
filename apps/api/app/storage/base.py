"""Storage provider protocol, value objects, and domain exceptions."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol


class StorageError(Exception):
    """Base error raised when an attachment storage operation fails."""


class StorageLimitExceededError(StorageError):
    """Raised while streaming if an upload exceeds the configured byte limit."""


class StorageObjectNotFoundError(StorageError):
    """Raised when a requested stored object key cannot be found."""


@dataclass(frozen=True)
class StoredObjectMetadata:
    """Metadata returned by a storage provider after atomic write."""

    object_key: str
    size_bytes: int
    sha256_checksum: str
    provider_name: str


class StorageProvider(Protocol):
    """Abstract storage contract decoupling attachment logic from underlying backends."""

    @property
    def provider_name(self) -> str: ...

    def store_stream(
        self,
        *,
        object_key: str,
        chunks: Iterator[bytes],
        max_bytes: int,
        content_type: str,
    ) -> StoredObjectMetadata: ...

    def open_stream(self, object_key: str) -> Iterator[bytes]: ...

    def delete_object(self, object_key: str) -> None: ...

    def cleanup_stale_temp_files(self, *, max_age_seconds: int = 3600) -> int: ...

    def check_availability(self) -> tuple[bool, str]: ...
