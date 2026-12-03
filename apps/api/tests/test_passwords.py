"""Tests for Argon2id password hashing, policy boundaries, malformed hashes, and rehash."""

import pytest
from app.core.config import Settings
from app.core.domain_errors import DomainValidationError
from app.security.passwords import hash_password, validate_password_policy, verify_password


def _fast_test_settings(
    *,
    time_cost: int = 2,
    memory_cost_kib: int = 19456,
    parallelism: int = 1,
) -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        argon2_time_cost=time_cost,
        argon2_memory_cost_kib=memory_cost_kib,
        argon2_parallelism=parallelism,
        password_min_length=12,
        password_max_length=128,
    )


def test_argon2id_hash_and_verify_roundtrip() -> None:
    settings = _fast_test_settings()
    secret = "correct-horse-battery-staple"
    hashed_one = hash_password(secret, settings)
    hashed_two = hash_password(secret, settings)

    assert hashed_one.startswith("$argon2id$")
    assert hashed_one != hashed_two
    assert secret not in hashed_one

    valid, needs_rehash = verify_password(hashed_one, secret, settings)
    assert valid is True
    assert needs_rehash is False

    invalid, needs_rehash_bad = verify_password(hashed_one, "wrong-passphrase-value", settings)
    assert invalid is False
    assert needs_rehash_bad is False


@pytest.mark.parametrize("malformed", ["", "not-a-hash", "$2b$12$fakebcrypt", "$argon2id$broken"])
def test_malformed_hash_fails_safely(malformed: str) -> None:
    settings = _fast_test_settings()
    valid, needs_rehash = verify_password(malformed, "correct-horse-battery-staple", settings)
    assert valid is False
    assert needs_rehash is False


def test_password_policy_boundaries() -> None:
    settings = _fast_test_settings()

    with pytest.raises(DomainValidationError):
        validate_password_policy("", settings)
    with pytest.raises(DomainValidationError):
        validate_password_policy("short-11-ch", settings)
    with pytest.raises(DomainValidationError):
        validate_password_policy("x" * 129, settings)

    # Exact min and max passphrases must succeed without truncation
    min_pw = "a" * 12
    max_pw = "z" * 128
    assert verify_password(hash_password(min_pw, settings), min_pw, settings) == (True, False)
    max_hash = hash_password(max_pw, settings)
    assert verify_password(max_hash, max_pw, settings) == (True, False)
    assert verify_password(max_hash, "z" * 129, settings) == (False, False)


def test_rehash_needed_detected_when_argon2_parameters_increase() -> None:
    old_settings = _fast_test_settings(time_cost=2)
    upgraded_settings = _fast_test_settings(time_cost=3)
    secret = "nexttrace-passphrase-2026"

    old_hash = hash_password(secret, old_settings)
    valid, needs_rehash = verify_password(old_hash, secret, upgraded_settings)
    assert valid is True
    assert needs_rehash is True
