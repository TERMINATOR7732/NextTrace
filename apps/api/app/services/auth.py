"""Authentication, session lifecycle, throttling, and audit service layer."""

import hashlib
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.logging import get_correlation_id
from app.models.auth import UserSession
from app.models.enums import (
    AccountStatus,
    AccountType,
    AuthAuditOutcome,
    AuthEventType,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
    ThrottleScope,
)
from app.models.membership import OrganizationMembership
from app.models.mixins import utc_now
from app.models.organization import Organization
from app.models.role import Role
from app.models.support_grant import OrganizationSupportGrant
from app.models.user import User
from app.repositories.auth import (
    AuthAuditRepository,
    CredentialRepository,
    SessionRepository,
    ThrottleRepository,
)
from app.repositories.identity import UserRepository
from app.schemas.auth import (
    AuthenticatedUserResponse,
    SupportOrganizationSummary,
    UserOrganizationSummary,
)
from app.security.passwords import (
    hash_password,
    verify_dummy_password,
    verify_password,
)
from app.security.tokens import (
    generate_csrf_nonce,
    generate_session_token,
    hash_client_ip,
    hash_session_token,
)

logger = logging.getLogger(__name__)


class AuthenticationError(Exception):
    """Raised when credentials or session validation fails."""

    def __init__(self, message: str = "Invalid email or password", status_code: int = 401) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class LoginThrottledError(AuthenticationError):
    """Raised when login attempts exceed configured throttling limits."""

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__(
            message="Too many authentication attempts. Please try again later.",
            status_code=429,
        )
        self.retry_after_seconds = max(1, retry_after_seconds)


@dataclass(frozen=True)
class AuthContext:
    """Validated server-side authentication context for protected endpoints."""

    user: User
    session: UserSession


@dataclass(frozen=True)
class LoginResult:
    """Outcome of a successful login, carrying raw token solely for HttpOnly cookie setting."""

    user: AuthenticatedUserResponse
    session: UserSession
    raw_session_token: str


def _ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _bucket_key(scope: ThrottleScope, raw_identifier: str) -> str:
    digest = hashlib.sha256(raw_identifier.encode("utf-8")).hexdigest()
    return f"{scope.value}:{digest}"


def _sanitize_user_agent(raw_ua: str | None) -> str | None:
    if not raw_ua:
        return None
    cleaned = " ".join(raw_ua.strip().split())
    return cleaned[:256] if cleaned else None


def get_user_organization_summaries(
    session: Session,
    user: User,
) -> list[UserOrganizationSummary]:
    """Return active organization memberships for an active customer user."""
    if user.account_type != AccountType.CUSTOMER.value or user.status != AccountStatus.ACTIVE.value:
        return []

    from app.tenancy.context import set_postgres_actor_context

    set_postgres_actor_context(session, actor_user_id=user.id)

    stmt = (
        select(Organization.id, Organization.name, Organization.slug, Role.key)
        .join(
            OrganizationMembership,
            OrganizationMembership.organization_id == Organization.id,
        )
        .join(Role, Role.id == OrganizationMembership.role_id)
        .where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.status == MembershipStatus.ACTIVE.value,
            Organization.status == OrganizationStatus.ACTIVE.value,
        )
        .order_by(Organization.name.asc(), Organization.id.asc())
    )
    rows = session.execute(stmt).all()
    return [
        UserOrganizationSummary(
            id=org_id,
            name=org_name,
            slug=org_slug,
            role_key=RoleKey(role_key),
        )
        for org_id, org_name, org_slug, role_key in rows
    ]


def get_user_internal_auth_context(
    session: Session,
    user: User,
) -> tuple[list[RoleKey], list[str], list[SupportOrganizationSummary]]:
    """Return roles, permissions, and active support-grant orgs for internal users."""
    if user.account_type != AccountType.INTERNAL.value or user.status != AccountStatus.ACTIVE.value:
        return [], [], []

    from app.authorization.service import resolve_global_authorization
    from app.tenancy.context import set_postgres_actor_context

    set_postgres_actor_context(session, actor_user_id=user.id)
    roles, perms = resolve_global_authorization(session, user=user)
    now = utc_now()
    stmt = (
        select(
            Organization.id,
            Organization.name,
            Organization.slug,
            OrganizationSupportGrant.expires_at,
        )
        .join(
            OrganizationSupportGrant,
            OrganizationSupportGrant.organization_id == Organization.id,
        )
        .where(
            OrganizationSupportGrant.user_id == user.id,
            OrganizationSupportGrant.revoked_at.is_(None),
            OrganizationSupportGrant.expires_at > now,
            Organization.status == OrganizationStatus.ACTIVE.value,
        )
        .order_by(Organization.name.asc(), OrganizationSupportGrant.expires_at.desc())
    )
    rows = session.execute(stmt).all()
    seen_orgs: set[object] = set()
    support_orgs: list[SupportOrganizationSummary] = []
    for org_id, org_name, org_slug, expires_at in rows:
        if org_id in seen_orgs:
            continue
        seen_orgs.add(org_id)
        support_orgs.append(
            SupportOrganizationSummary(
                id=org_id,
                name=org_name,
                slug=org_slug,
                expires_at=expires_at,
            )
        )
    return list(roles), sorted(perms), support_orgs


def to_authenticated_user_response(
    user: User,
    *,
    organizations: list[UserOrganizationSummary] | None = None,
    global_roles: list[RoleKey] | None = None,
    permissions: list[str] | None = None,
    support_organizations: list[SupportOrganizationSummary] | None = None,
) -> AuthenticatedUserResponse:
    """Convert ORM User into minimal safe AuthenticatedUserResponse."""
    return AuthenticatedUserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        account_type=AccountType(user.account_type),
        status=AccountStatus(user.status),
        organizations=organizations or [],
        global_roles=global_roles or [],
        permissions=permissions or [],
        support_organizations=support_organizations or [],
    )


def set_user_password(
    session: Session,
    *,
    user: User,
    plain_password: str,
    settings: Settings,
) -> None:
    """Set or rotate a user's Argon2id credential (administrative/test helper)."""
    hashed = hash_password(plain_password, settings)
    CredentialRepository(session).upsert_for_user(
        user_id=user.id,
        password_hash=hashed,
        changed_at=utc_now(),
    )


def _check_throttle(
    throttle_repo: ThrottleRepository,
    *,
    normalized_email: str,
    client_ip: str | None,
    settings: Settings,
    now: datetime,
) -> int | None:
    """Return remaining retry-after seconds if any relevant bucket is currently blocked."""
    throttle_repo.prune_expired(now)

    buckets_to_check: list[str] = [_bucket_key(ThrottleScope.ACCOUNT, normalized_email)]
    if client_ip:
        buckets_to_check.append(_bucket_key(ThrottleScope.IP, client_ip))

    max_remaining = 0
    for key in buckets_to_check:
        bucket = throttle_repo.get_by_bucket_key(key)
        if bucket is None or bucket.blocked_until is None:
            continue
        blocked_until = _ensure_utc(bucket.blocked_until)
        if blocked_until > now:
            remaining = int((blocked_until - now).total_seconds()) + 1
            max_remaining = max(max_remaining, remaining)

    return max_remaining if max_remaining > 0 else None


def _record_failed_attempt(
    throttle_repo: ThrottleRepository,
    *,
    normalized_email: str,
    client_ip: str | None,
    settings: Settings,
    now: datetime,
) -> None:
    """Increment account and IP failure buckets with bounded window and retention."""
    window = timedelta(seconds=settings.login_attempt_window_seconds)
    lockout = timedelta(seconds=settings.login_lockout_seconds)
    retention = timedelta(seconds=settings.login_attempt_retention_seconds)

    targets: list[tuple[ThrottleScope, str]] = [
        (ThrottleScope.ACCOUNT, _bucket_key(ThrottleScope.ACCOUNT, normalized_email)),
    ]
    if client_ip:
        targets.append((ThrottleScope.IP, _bucket_key(ThrottleScope.IP, client_ip)))

    for scope, key in targets:
        bucket = throttle_repo.get_by_bucket_key(key)
        if bucket is None:
            new_count = 1
            blocked_until = (
                now + lockout if new_count >= settings.login_max_failed_attempts else None
            )
            throttle_repo.create_bucket(
                bucket_key=key,
                scope=scope.value,
                failed_count=new_count,
                window_started_at=now,
                blocked_until=blocked_until,
                expires_at=now + retention,
            )
            continue

        window_start = _ensure_utc(bucket.window_started_at)
        if now - window_start > window:
            bucket.failed_count = 1
            bucket.window_started_at = now
            bucket.blocked_until = None
        else:
            bucket.failed_count += 1
            if bucket.failed_count >= settings.login_max_failed_attempts:
                bucket.blocked_until = now + lockout
        bucket.expires_at = now + retention


def authenticate_with_password(
    session: Session,
    *,
    normalized_email: str,
    plain_password: str,
    settings: Settings,
    client_ip: str | None = None,
    user_agent: str | None = None,
    prior_raw_session_token: str | None = None,
) -> LoginResult:
    """Authenticate user credentials, apply throttling, rotate session, and emit audit event."""
    now = utc_now()
    correlation_id = get_correlation_id()
    ip_hash = hash_client_ip(client_ip, settings)

    user_repo = UserRepository(session)
    cred_repo = CredentialRepository(session)
    session_repo = SessionRepository(session)
    throttle_repo = ThrottleRepository(session)
    audit_repo = AuthAuditRepository(session)

    blocked_seconds = _check_throttle(
        throttle_repo,
        normalized_email=normalized_email,
        client_ip=client_ip,
        settings=settings,
        now=now,
    )
    if blocked_seconds is not None:
        audit_repo.record(
            event_type=AuthEventType.LOGIN_THROTTLED.value,
            outcome=AuthAuditOutcome.FAILURE.value,
            correlation_id=correlation_id,
            reason="throttled",
            client_ip_hash=ip_hash,
        )
        session.commit()
        raise LoginThrottledError(retry_after_seconds=blocked_seconds)

    user = user_repo.get_by_email(normalized_email)
    credential = cred_repo.get_by_user_id(user.id) if user is not None else None

    if user is None or credential is None:
        verify_dummy_password(plain_password, settings)
        _record_failed_attempt(
            throttle_repo,
            normalized_email=normalized_email,
            client_ip=client_ip,
            settings=settings,
            now=now,
        )
        audit_repo.record(
            event_type=AuthEventType.LOGIN_FAILED.value,
            outcome=AuthAuditOutcome.FAILURE.value,
            user_id=user.id if user is not None else None,
            correlation_id=correlation_id,
            reason="invalid_credentials",
            client_ip_hash=ip_hash,
        )
        session.commit()
        raise AuthenticationError("Invalid email or password")

    valid_password, needs_rehash = verify_password(
        credential.password_hash, plain_password, settings
    )
    if not valid_password:
        _record_failed_attempt(
            throttle_repo,
            normalized_email=normalized_email,
            client_ip=client_ip,
            settings=settings,
            now=now,
        )
        audit_repo.record(
            event_type=AuthEventType.LOGIN_FAILED.value,
            outcome=AuthAuditOutcome.FAILURE.value,
            user_id=user.id,
            correlation_id=correlation_id,
            reason="invalid_credentials",
            client_ip_hash=ip_hash,
        )
        session.commit()
        raise AuthenticationError("Invalid email or password")

    if not user.is_active:
        _record_failed_attempt(
            throttle_repo,
            normalized_email=normalized_email,
            client_ip=client_ip,
            settings=settings,
            now=now,
        )
        audit_repo.record(
            event_type=AuthEventType.LOGIN_REJECTED_INACTIVE.value,
            outcome=AuthAuditOutcome.FAILURE.value,
            user_id=user.id,
            correlation_id=correlation_id,
            reason=f"account_{user.status}",
            client_ip_hash=ip_hash,
        )
        session.commit()
        raise AuthenticationError("Invalid email or password")

    if needs_rehash:
        cred_repo.upsert_for_user(
            user_id=user.id,
            password_hash=hash_password(plain_password, settings),
            changed_at=now,
        )

    # Clear account-scoped throttle bucket on verified active login.
    throttle_repo.delete_by_bucket_key(_bucket_key(ThrottleScope.ACCOUNT, normalized_email))

    # Rotate any prior active session held by the browser cookie.
    if prior_raw_session_token:
        prior_session = session_repo.get_by_token_hash(hash_session_token(prior_raw_session_token))
        if prior_session is not None and prior_session.revoked_at is None:
            session_repo.revoke(
                prior_session,
                reason="session_rotated_on_login",
                revoked_at=now,
            )
            audit_repo.record(
                event_type=AuthEventType.SESSION_REVOKED.value,
                outcome=AuthAuditOutcome.SUCCESS.value,
                user_id=prior_session.user_id,
                session_id=prior_session.id,
                correlation_id=correlation_id,
                reason="session_rotated_on_login",
                client_ip_hash=ip_hash,
            )

    raw_token = generate_session_token()
    idle_expires = now + timedelta(seconds=settings.session_idle_timeout_seconds)
    absolute_expires = now + timedelta(seconds=settings.session_absolute_timeout_seconds)
    new_session = session_repo.create(
        user_id=user.id,
        token_hash=hash_session_token(raw_token),
        csrf_nonce=generate_csrf_nonce(),
        created_at=now,
        idle_expires_at=idle_expires,
        absolute_expires_at=absolute_expires,
        client_ip_hash=ip_hash,
        user_agent=_sanitize_user_agent(user_agent),
    )

    audit_repo.record(
        event_type=AuthEventType.LOGIN_SUCCEEDED.value,
        outcome=AuthAuditOutcome.SUCCESS.value,
        user_id=user.id,
        session_id=new_session.id,
        correlation_id=correlation_id,
        reason="password_verified",
        client_ip_hash=ip_hash,
    )
    session.commit()

    organizations = get_user_organization_summaries(session, user)
    global_roles, permissions, support_orgs = get_user_internal_auth_context(session, user)

    return LoginResult(
        user=to_authenticated_user_response(
            user,
            organizations=organizations,
            global_roles=global_roles,
            permissions=permissions,
            support_organizations=support_orgs,
        ),
        session=new_session,
        raw_session_token=raw_token,
    )


def validate_session_token(
    session: Session,
    *,
    raw_token: str | None,
    settings: Settings,
    client_ip: str | None = None,
) -> AuthContext:
    """Validate opaque cookie token, session lifecycle, and user account status."""
    if not raw_token or not raw_token.strip():
        raise AuthenticationError("Authentication required")

    now = utc_now()
    correlation_id = get_correlation_id()
    ip_hash = hash_client_ip(client_ip, settings)

    session_repo = SessionRepository(session)
    user_repo = UserRepository(session)
    audit_repo = AuthAuditRepository(session)

    user_session = session_repo.get_by_token_hash(hash_session_token(raw_token.strip()))
    if user_session is None:
        raise AuthenticationError("Invalid or expired session")

    if user_session.revoked_at is not None:
        raise AuthenticationError("Invalid or expired session")

    absolute_exp = _ensure_utc(user_session.absolute_expires_at)
    idle_exp = _ensure_utc(user_session.idle_expires_at)

    if now >= absolute_exp:
        session_repo.revoke(user_session, reason="absolute_expired", revoked_at=now)
        audit_repo.record(
            event_type=AuthEventType.SESSION_EXPIRED.value,
            outcome=AuthAuditOutcome.FAILURE.value,
            user_id=user_session.user_id,
            session_id=user_session.id,
            correlation_id=correlation_id,
            reason="absolute_expired",
            client_ip_hash=ip_hash,
        )
        session.commit()
        raise AuthenticationError("Invalid or expired session")

    if now >= idle_exp:
        session_repo.revoke(user_session, reason="idle_expired", revoked_at=now)
        audit_repo.record(
            event_type=AuthEventType.SESSION_EXPIRED.value,
            outcome=AuthAuditOutcome.FAILURE.value,
            user_id=user_session.user_id,
            session_id=user_session.id,
            correlation_id=correlation_id,
            reason="idle_expired",
            client_ip_hash=ip_hash,
        )
        session.commit()
        raise AuthenticationError("Invalid or expired session")

    user = user_repo.get_by_id(user_session.user_id)
    if user is None or not user.is_active:
        session_repo.revoke(user_session, reason="user_inactive", revoked_at=now)
        audit_repo.record(
            event_type=AuthEventType.SESSION_REVOKED.value,
            outcome=AuthAuditOutcome.FAILURE.value,
            user_id=user_session.user_id,
            session_id=user_session.id,
            correlation_id=correlation_id,
            reason="user_inactive",
            client_ip_hash=ip_hash,
        )
        session.commit()
        raise AuthenticationError("Invalid or expired session")

    next_idle = min(
        now + timedelta(seconds=settings.session_idle_timeout_seconds),
        absolute_exp,
    )
    session_repo.touch_activity(
        user_session,
        last_seen_at=now,
        idle_expires_at=next_idle,
    )
    session.commit()
    return AuthContext(user=user, session=user_session)


def logout_session(
    session: Session,
    *,
    auth_context: AuthContext,
    settings: Settings,
    client_ip: str | None = None,
) -> None:
    """Revoke the current session and record a logout audit event."""
    now = utc_now()
    correlation_id = get_correlation_id()
    ip_hash = hash_client_ip(client_ip, settings)

    SessionRepository(session).revoke(
        auth_context.session,
        reason="user_logout",
        revoked_at=now,
    )
    AuthAuditRepository(session).record(
        event_type=AuthEventType.LOGOUT.value,
        outcome=AuthAuditOutcome.SUCCESS.value,
        user_id=auth_context.user.id,
        session_id=auth_context.session.id,
        correlation_id=correlation_id,
        reason="user_logout",
        client_ip_hash=ip_hash,
    )
    session.commit()
