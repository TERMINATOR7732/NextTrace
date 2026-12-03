"""Cryptographic opaque session tokens, session-bound CSRF HMACs, and IP hashing."""

import hashlib
import hmac
import secrets
import uuid

from app.core.config import Settings


def generate_session_token() -> str:
    """Generate a 256-bit cryptographically random opaque session token."""
    return secrets.token_urlsafe(32)


def hash_session_token(raw_token: str) -> str:
    """Hash a raw opaque session token with SHA-256 before database lookup/storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_csrf_nonce() -> str:
    """Generate a per-session 256-bit nonce used to bind CSRF tokens to a session."""
    return secrets.token_hex(32)


def compute_csrf_token(session_id: uuid.UUID, csrf_nonce: str, settings: Settings) -> str:
    """Derive a deterministic session-bound CSRF token via HMAC-SHA256."""
    key = settings.effective_csrf_secret.encode("utf-8")
    message = f"{session_id}:{csrf_nonce}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def verify_csrf_token(
    provided_token: str | None,
    session_id: uuid.UUID,
    csrf_nonce: str,
    settings: Settings,
) -> bool:
    """Verify a client-submitted CSRF token in constant time."""
    if not provided_token:
        return False
    expected = compute_csrf_token(session_id, csrf_nonce, settings)
    return hmac.compare_digest(provided_token.strip(), expected)


def hash_client_ip(client_ip: str | None, settings: Settings) -> str | None:
    """Hash client IP with HMAC-SHA256 so throttle/audit rows avoid raw IP storage."""
    if not client_ip:
        return None
    normalized = client_ip.strip()
    if not normalized:
        return None
    key = settings.effective_csrf_secret.encode("utf-8")
    return hmac.new(key, normalized.encode("utf-8"), hashlib.sha256).hexdigest()
