"""Storage provider abstractions and implementations for attachment blobs."""

from app.storage.base import (
    StorageError,
    StorageLimitExceededError,
    StorageObjectNotFoundError,
    StorageProvider,
    StoredObjectMetadata,
)
from app.storage.factory import get_storage_provider
from app.storage.local import LocalFilesystemStorageProvider
from app.storage.s3 import S3ClientProtocol, S3CompatibleStorageProvider

__all__ = [
    "LocalFilesystemStorageProvider",
    "S3ClientProtocol",
    "S3CompatibleStorageProvider",
    "StorageError",
    "StorageLimitExceededError",
    "StorageObjectNotFoundError",
    "StorageProvider",
    "StoredObjectMetadata",
    "get_storage_provider",
]
