"""Argon2id password hashing, policy validation, and rehash verification."""

from functools import lru_cache

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import Settings
from app.core.domain_errors import DomainValidationError


def build_password_hasher(settings: Settings) -> PasswordHasher:
    """Create an explicit Argon2id PasswordHasher from validated settings."""
    return PasswordHasher(
        time_cost=settings.argon2_time_cost,
        memory_cost=settings.argon2_memory_cost_kib,
        parallelism=settings.argon2_parallelism,
        hash_len=32,
        salt_len=16,
        type=Type.ID,
    )


def validate_password_policy(plain_password: str, settings: Settings) -> None:
    """Enforce bounded minimum/maximum password lengths without silent truncation."""
    if not plain_password:
        raise DomainValidationError("Password must not be empty")
    if len(plain_password) < settings.password_min_length:
        raise DomainValidationError(
            f"Password must be at least {settings.password_min_length} characters long"
        )
    if len(plain_password) > settings.password_max_length:
        raise DomainValidationError(
            f"Password must not exceed {settings.password_max_length} characters"
        )


def hash_password(plain_password: str, settings: Settings) -> str:
    """Validate password policy and hash using Argon2id."""
    validate_password_policy(plain_password, settings)
    hasher = build_password_hasher(settings)
    return hasher.hash(plain_password)


def verify_password(
    stored_hash: str,
    plain_password: str,
    settings: Settings,
) -> tuple[bool, bool]:
    """Verify a password against a stored Argon2id hash.

    Returns (is_valid, needs_rehash). Malformed hashes or oversized inputs fail safely.
    """
    if not plain_password or len(plain_password) > settings.password_max_length:
        return False, False
    if not stored_hash or not stored_hash.startswith("$argon2id$"):
        return False, False

    hasher = build_password_hasher(settings)
    try:
        hasher.verify(stored_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError, VerificationError, ValueError):
        return False, False

    return True, hasher.check_needs_rehash(stored_hash)


@lru_cache(maxsize=4)
def _dummy_argon2_hash(time_cost: int, memory_cost: int, parallelism: int) -> str:
    hasher = PasswordHasher(
        time_cost=time_cost,
        memory_cost=memory_cost,
        parallelism=parallelism,
        hash_len=32,
        salt_len=16,
        type=Type.ID,
    )
    return hasher.hash("nexttrace-dummy-timing-equalizer-value")


def verify_dummy_password(plain_password: str, settings: Settings) -> None:
    """Run an Argon2id verification on unknown/missing credentials to equalize timing."""
    dummy_hash = _dummy_argon2_hash(
        settings.argon2_time_cost,
        settings.argon2_memory_cost_kib,
        settings.argon2_parallelism,
    )
    verify_password(dummy_hash, plain_password, settings)
