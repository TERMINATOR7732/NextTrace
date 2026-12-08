"""S3-compatible object storage provider contract (no live bucket provisioned)."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from typing import Any, Protocol

from app.storage.base import (
    StorageError,
    StorageLimitExceededError,
    StorageObjectNotFoundError,
    StoredObjectMetadata,
)


class S3ClientProtocol(Protocol):
    """Minimal S3 client interface compatible with boto3 or test doubles."""

    def put_object(
        self,
        *,
        Bucket: str,
        Key: str,
        Body: bytes,
        ContentType: str,
        Metadata: dict[str, str] | None = None,
    ) -> dict[str, Any]: ...

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]: ...

    def delete_object(self, *, Bucket: str, Key: str) -> dict[str, Any]: ...


class S3CompatibleStorageProvider:
    """S3-compatible storage provider failing closed when unconfigured."""

    def __init__(
        self,
        *,
        bucket: str | None,
        client: S3ClientProtocol | None = None,
    ) -> None:
        self._bucket = (bucket or "").strip()
        self._client = client

    @property
    def provider_name(self) -> str:
        return "s3"

    def _require_client(self) -> tuple[str, S3ClientProtocol]:
        if not self._bucket or self._client is None:
            raise StorageError(
                "S3-compatible storage provider is configured without an active bucket/client"
            )
        return self._bucket, self._client

    def store_stream(
        self,
        *,
        object_key: str,
        chunks: Iterator[bytes],
        max_bytes: int,
        content_type: str,
    ) -> StoredObjectMetadata:
        bucket, client = self._require_client()
        hasher = hashlib.sha256()
        buffer = bytearray()
        total_bytes = 0

        for chunk in chunks:
            if not chunk:
                continue
            total_bytes += len(chunk)
            if total_bytes > max_bytes:
                raise StorageLimitExceededError(
                    f"Upload exceeds maximum allowed size of {max_bytes} bytes"
                )
            hasher.update(chunk)
            buffer.extend(chunk)

        if total_bytes == 0:
            raise StorageError("Empty file uploads are not permitted")

        checksum = hasher.hexdigest()
        client.put_object(
            Bucket=bucket,
            Key=object_key,
            Body=bytes(buffer),
            ContentType=content_type,
            Metadata={"sha256": checksum},
        )
        return StoredObjectMetadata(
            object_key=object_key,
            size_bytes=total_bytes,
            sha256_checksum=checksum,
            provider_name=self.provider_name,
        )

    def open_stream(self, object_key: str) -> Iterator[bytes]:
        bucket, client = self._require_client()
        try:
            response = client.get_object(Bucket=bucket, Key=object_key)
        except Exception as exc:
            raise StorageObjectNotFoundError("Stored attachment object not found") from exc

        body = response.get("Body")
        if body is None:
            raise StorageObjectNotFoundError("Stored attachment object body missing")

        def _reader() -> Iterator[bytes]:
            if hasattr(body, "iter_chunks"):
                for chunk in body.iter_chunks(chunk_size=65536):
                    if chunk:
                        yield bytes(chunk)
            elif hasattr(body, "read"):
                while True:
                    chunk = body.read(65536)
                    if not chunk:
                        break
                    yield bytes(chunk)
            else:
                yield bytes(body)

        return _reader()

    def delete_object(self, object_key: str) -> None:
        bucket, client = self._require_client()
        client.delete_object(Bucket=bucket, Key=object_key)

    def cleanup_stale_temp_files(self, *, max_age_seconds: int = 3600) -> int:
        del max_age_seconds
        return 0

    def check_availability(self) -> tuple[bool, str]:
        """Fail closed unless both bucket and live S3 client are configured."""
        if not self._bucket or self._client is None:
            return False, "not_configured"
        return True, "ok"
