"""Persistence repositories for credentials, sessions, throttling, and auth audit events."""

import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.auth import (
    AuthAuditEvent,
    AuthLoginAttempt,
    UserCredential,
    UserSession,
)
from app.models.mixins import utc_now


class CredentialRepository:
    """Persistence operations for UserCredential."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_user_id(self, user_id: uuid.UUID) -> UserCredential | None:
        stmt = select(UserCredential).where(UserCredential.user_id == user_id)
        return self._session.scalar(stmt)

    def upsert_for_user(
        self,
        *,
        user_id: uuid.UUID,
        password_hash: str,
        changed_at: datetime | None = None,
    ) -> UserCredential:
        now = changed_at or utc_now()
        existing = self.get_by_user_id(user_id)
        if existing is not None:
            existing.password_hash = password_hash
            existing.password_changed_at = now
            self._session.flush()
            return existing

        credential = UserCredential(
            user_id=user_id,
            password_hash=password_hash,
            password_changed_at=now,
        )
        self._session.add(credential)
        self._session.flush()
        return credential


class SessionRepository:
    """Persistence operations for server-managed UserSession records."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self,
        *,
        user_id: uuid.UUID,
        token_hash: str,
        csrf_nonce: str,
        created_at: datetime,
        idle_expires_at: datetime,
        absolute_expires_at: datetime,
        client_ip_hash: str | None,
        user_agent: str | None,
    ) -> UserSession:
        record = UserSession(
            user_id=user_id,
            token_hash=token_hash,
            csrf_nonce=csrf_nonce,
            created_at=created_at,
            last_seen_at=created_at,
            idle_expires_at=idle_expires_at,
            absolute_expires_at=absolute_expires_at,
            client_ip_hash=client_ip_hash,
            user_agent=user_agent,
        )
        self._session.add(record)
        self._session.flush()
        return record

    def get_by_token_hash(self, token_hash: str) -> UserSession | None:
        stmt = select(UserSession).where(UserSession.token_hash == token_hash)
        return self._session.scalar(stmt)

    def revoke(self, user_session: UserSession, *, reason: str, revoked_at: datetime) -> None:
        if user_session.revoked_at is None:
            user_session.revoked_at = revoked_at
            user_session.revocation_reason = reason
            self._session.flush()

    def touch_activity(
        self,
        user_session: UserSession,
        *,
        last_seen_at: datetime,
        idle_expires_at: datetime,
    ) -> None:
        user_session.last_seen_at = last_seen_at
        user_session.idle_expires_at = idle_expires_at
        self._session.flush()


class ThrottleRepository:
    """Persistence operations for durable database-backed login throttling."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_bucket_key(self, bucket_key: str) -> AuthLoginAttempt | None:
        stmt = select(AuthLoginAttempt).where(AuthLoginAttempt.bucket_key == bucket_key)
        return self._session.scalar(stmt)

    def create_bucket(
        self,
        *,
        bucket_key: str,
        scope: str,
        failed_count: int,
        window_started_at: datetime,
        blocked_until: datetime | None,
        expires_at: datetime,
    ) -> AuthLoginAttempt:
        bucket = AuthLoginAttempt(
            bucket_key=bucket_key,
            scope=scope,
            failed_count=failed_count,
            window_started_at=window_started_at,
            blocked_until=blocked_until,
            expires_at=expires_at,
        )
        self._session.add(bucket)
        self._session.flush()
        return bucket

    def delete_by_bucket_key(self, bucket_key: str) -> None:
        self._session.execute(
            delete(AuthLoginAttempt).where(AuthLoginAttempt.bucket_key == bucket_key)
        )
        self._session.flush()

    def prune_expired(self, now: datetime) -> None:
        self._session.execute(
            delete(AuthLoginAttempt).where(AuthLoginAttempt.expires_at <= now)
        )
        self._session.flush()


class AuthAuditRepository:
    """Append-only persistence for authentication audit events."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def record(
        self,
        *,
        event_type: str,
        outcome: str,
        user_id: uuid.UUID | None = None,
        session_id: uuid.UUID | None = None,
        correlation_id: str | None = None,
        reason: str | None = None,
        client_ip_hash: str | None = None,
    ) -> AuthAuditEvent:
        event = AuthAuditEvent(
            event_type=event_type,
            outcome=outcome,
            user_id=user_id,
            session_id=session_id,
            correlation_id=correlation_id,
            reason=reason,
            client_ip_hash=client_ip_hash,
        )
        self._session.add(event)
        self._session.flush()
        return event

    def list_for_user(self, user_id: uuid.UUID) -> list[AuthAuditEvent]:
        stmt = (
            select(AuthAuditEvent)
            .where(AuthAuditEvent.user_id == user_id)
            .order_by(AuthAuditEvent.created_at)
        )
        return list(self._session.scalars(stmt).all())
