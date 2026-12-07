"""Storage provider factory enforcing explicit configuration without silent fallback."""

from app.core.config import Settings
from app.storage.base import StorageError, StorageProvider
from app.storage.local import LocalFilesystemStorageProvider
from app.storage.s3 import S3CompatibleStorageProvider


def get_storage_provider(settings: Settings) -> StorageProvider:
    """Return the explicitly configured storage provider; never silently fall back."""
    if settings.attachment_storage_provider == "local":
        return LocalFilesystemStorageProvider(settings.attachment_local_root)
    if settings.attachment_storage_provider == "s3":
        # Never fall back to local storage if S3 is configured without an active client.
        return S3CompatibleStorageProvider(bucket=settings.attachment_s3_bucket, client=None)
    raise StorageError(f"Unsupported storage provider: {settings.attachment_storage_provider}")
