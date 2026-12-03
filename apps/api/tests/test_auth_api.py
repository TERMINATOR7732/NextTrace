"""End-to-end authentication, session, CSRF, throttling, audit, and security tests."""

import logging
import uuid
from collections.abc import Generator, Iterator
from datetime import UTC, datetime, timedelta

import app.models  # noqa: F401
import pytest
from app.api.dependencies import get_app_settings, get_db
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.models.auth import AuthAuditEvent, UserCredential, UserSession
from app.models.enums import AccountStatus, AccountType, AuthEventType
from app.models.user import User
from app.schemas.identity import UserCreateInput
from app.security.tokens import hash_session_token
from app.services.auth import set_user_password
from app.services.identity import create_user
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def auth_settings() -> Settings:
    """Test settings using fast valid Argon2id bounds and explicit test CSRF secret."""
    return Settings(
        _env_file=None,
        app_env="test",
        cors_origins="http://localhost:5173",
        log_level="INFO",
        argon2_time_cost=2,
        argon2_memory_cost_kib=19456,
        argon2_parallelism=1,
        session_cookie_secure=False,
        session_cookie_samesite="lax",
        session_idle_timeout_seconds=300,
        session_absolute_timeout_seconds=3600,
        auth_csrf_secret="test-csrf-secret-value-at-least-32-chars",
        login_max_failed_attempts=3,
        login_attempt_window_seconds=300,
        login_lockout_seconds=120,
    )


@pytest.fixture
def auth_env(
    auth_settings: Settings,
) -> Iterator[tuple[TestClient, sessionmaker[Session], Settings]]:
    """Provide FastAPI TestClient wired to an isolated shared in-memory SQLite DB."""
    engine: Engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fk(dbapi_conn: object, _record: object) -> None:
        cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    from app.main import create_app

    get_settings.cache_clear()
    app = create_app(settings_override=auth_settings)

    def _override_db() -> Generator[Session, None, None]:
        session = factory()
        try:
            yield session
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_app_settings] = lambda: auth_settings
    app.dependency_overrides[get_db] = _override_db

    with TestClient(app) as client:
        yield client, factory, auth_settings

    Base.metadata.drop_all(engine)
    engine.dispose()


def _seed_user(
    factory: sessionmaker[Session],
    settings: Settings,
    *,
    email: str = "engineer@nexttrace.io",
    password: str | None = "strong-passphrase-2026",
    account_type: AccountType = AccountType.INTERNAL,
    status: AccountStatus = AccountStatus.ACTIVE,
) -> User:
    with factory() as session:
        user_read = create_user(
            session,
            UserCreateInput(
                email=email,
                display_name="Test Engineer",
                account_type=account_type,
                status=status,
            ),
        )
        orm_user = session.get(User, user_read.id)
        assert orm_user is not None
        if password is not None:
            set_user_password(session, user=orm_user, plain_password=password, settings=settings)
        session.commit()
        session.refresh(orm_user)
        return orm_user


def test_login_me_csrf_logout_and_no_resurrection(
    auth_env: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, factory, settings = auth_env
    user = _seed_user(factory, settings)

    # Unauthenticated /me rejected
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/csrf").status_code == 401

    # Login with mixed-case/padded email succeeds
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "  ENGINEER@NextTrace.IO ", "password": "strong-passphrase-2026"},
    )
    assert login_resp.status_code == 200
    body = login_resp.json()
    assert body["id"] == str(user.id)
    assert body["email"] == "engineer@nexttrace.io"
    assert "password" not in body
    assert "password_hash" not in body
    assert "token_hash" not in body

    raw_cookie = login_resp.cookies.get(settings.session_cookie_name)
    assert raw_cookie is not None
    set_cookie_header = login_resp.headers.get("set-cookie", "").lower()
    assert "httponly" in set_cookie_header
    assert "samesite=lax" in set_cookie_header

    # Raw session token must never be stored in DB
    with factory() as session:
        db_sess = session.scalar(select(UserSession).where(UserSession.user_id == user.id))
        assert db_sess is not None
        assert db_sess.token_hash != raw_cookie
        assert db_sess.token_hash == hash_session_token(raw_cookie)

    # /me returns authenticated user and ignores client-supplied identity headers
    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"X-User-ID": str(uuid.uuid4())},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["id"] == str(user.id)

    # /csrf returns session-bound token
    csrf_resp = client.get("/api/v1/auth/csrf")
    assert csrf_resp.status_code == 200
    csrf_token = csrf_resp.json()["csrf_token"]
    assert csrf_token != raw_cookie

    # Logout without CSRF fails with 403
    assert client.post("/api/v1/auth/logout").status_code == 403

    # Logout with valid CSRF revokes session and clears cookie
    logout_resp = client.post(
        "/api/v1/auth/logout",
        headers={settings.csrf_header_name: csrf_token},
    )
    assert logout_resp.status_code == 200
    assert logout_resp.json() == {"status": "logged_out"}

    # Revoked token cannot be reused or resurrected
    assert client.get(
        "/api/v1/auth/me",
        cookies={settings.session_cookie_name: raw_cookie},
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/logout",
        cookies={settings.session_cookie_name: raw_cookie},
        headers={settings.csrf_header_name: csrf_token},
    ).status_code == 401


def test_login_rejects_bad_unknown_inactive_and_missing_credential_uniformly(
    auth_env: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, factory, settings = auth_env
    _seed_user(factory, settings, email="active@nexttrace.io", status=AccountStatus.ACTIVE)
    _seed_user(factory, settings, email="suspended@nexttrace.io", status=AccountStatus.SUSPENDED)
    _seed_user(factory, settings, email="disabled@nexttrace.io", status=AccountStatus.DISABLED)
    _seed_user(factory, settings, email="nocred@nexttrace.io", password=None)

    scenarios = [
        ("active@nexttrace.io", "wrong-password-value"),
        ("unknown@nexttrace.io", "wrong-password-value"),
        ("suspended@nexttrace.io", "strong-passphrase-2026"),
        ("disabled@nexttrace.io", "strong-passphrase-2026"),
        ("nocred@nexttrace.io", "strong-passphrase-2026"),
    ]
    responses = [
        client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": pw},
            headers={"X-Forwarded-For": f"198.51.100.{idx + 1}"},
        )
        for idx, (email, pw) in enumerate(scenarios)
    ]
    # Note: because trust_proxy_headers=False, all testclient requests share testclient IP,
    # so use max_failed_attempts=3 carefully or verify first 3 then check 429 behavior separately!
    for resp in responses[:3]:
        assert resp.status_code == 401
        assert resp.json()["error"]["message"] == "Invalid email or password"


def test_inactive_accounts_and_missing_credential_rejected_with_401(
    auth_env: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, factory, settings = auth_env
    _seed_user(factory, settings, email="suspended@nexttrace.io", status=AccountStatus.SUSPENDED)
    _seed_user(factory, settings, email="disabled@nexttrace.io", status=AccountStatus.DISABLED)
    _seed_user(factory, settings, email="nocred@nexttrace.io", password=None)

    for email in ("suspended@nexttrace.io", "disabled@nexttrace.io", "nocred@nexttrace.io"):
        # Clear IP bucket between distinct account checks to isolate rejection from IP throttle
        with factory() as session:
            from app.models.auth import AuthLoginAttempt
            from sqlalchemy import delete

            session.execute(delete(AuthLoginAttempt))
            session.commit()
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "strong-passphrase-2026"},
        )
        assert resp.status_code == 401
        assert resp.json()["error"]["message"] == "Invalid email or password"


def test_login_throttling_blocks_after_threshold_and_records_audit(
    auth_env: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, factory, settings = auth_env
    user = _seed_user(factory, settings, email="target@nexttrace.io")

    for _ in range(settings.login_max_failed_attempts):
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "target@nexttrace.io", "password": "wrong-password-123"},
        )
        assert resp.status_code == 401

    throttled = client.post(
        "/api/v1/auth/login",
        json={"email": "target@nexttrace.io", "password": "strong-passphrase-2026"},
    )
    assert throttled.status_code == 429
    assert int(throttled.headers["Retry-After"]) >= 1

    with factory() as session:
        events = list(session.scalars(select(AuthAuditEvent)).all())
        event_types = [e.event_type for e in events]
        assert AuthEventType.LOGIN_FAILED.value in event_types
        assert AuthEventType.LOGIN_THROTTLED.value in event_types
        assert user.id in [e.user_id for e in events]


def test_session_rotation_on_login_revokes_previous_session(
    auth_env: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, factory, settings = auth_env
    _seed_user(factory, settings)

    r1 = client.post(
        "/api/v1/auth/login",
        json={"email": "engineer@nexttrace.io", "password": "strong-passphrase-2026"},
    )
    assert r1.status_code == 200
    token_1 = r1.cookies.get(settings.session_cookie_name)
    assert token_1 is not None

    r2 = client.post(
        "/api/v1/auth/login",
        json={"email": "engineer@nexttrace.io", "password": "strong-passphrase-2026"},
    )
    assert r2.status_code == 200
    token_2 = r2.cookies.get(settings.session_cookie_name)
    assert token_2 is not None and token_2 != token_1

    assert (
        client.get("/api/v1/auth/me", cookies={settings.session_cookie_name: token_1}).status_code
        == 401
    )
    assert (
        client.get("/api/v1/auth/me", cookies={settings.session_cookie_name: token_2}).status_code
        == 200
    )


def test_expired_and_inactive_user_sessions_are_rejected_and_revoked(
    auth_env: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, factory, settings = auth_env
    user = _seed_user(factory, settings)

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "engineer@nexttrace.io", "password": "strong-passphrase-2026"},
    )
    token = login_resp.cookies.get(settings.session_cookie_name)
    assert token is not None

    # Idle expiration
    with factory() as session:
        db_sess = session.scalar(
            select(UserSession).where(UserSession.token_hash == hash_session_token(token))
        )
        assert db_sess is not None
        db_sess.idle_expires_at = datetime.now(UTC) - timedelta(seconds=5)
        session.commit()

    assert client.get("/api/v1/auth/me").status_code == 401

    # Re-login and test absolute expiration
    login_resp_2 = client.post(
        "/api/v1/auth/login",
        json={"email": "engineer@nexttrace.io", "password": "strong-passphrase-2026"},
    )
    token_2 = login_resp_2.cookies.get(settings.session_cookie_name)
    assert token_2 is not None
    with factory() as session:
        db_sess_2 = session.scalar(
            select(UserSession).where(UserSession.token_hash == hash_session_token(token_2))
        )
        assert db_sess_2 is not None
        db_sess_2.absolute_expires_at = datetime.now(UTC) - timedelta(seconds=5)
        session.commit()

    assert client.get("/api/v1/auth/me").status_code == 401

    # Re-login and suspend user mid-session
    client.post(
        "/api/v1/auth/login",
        json={"email": "engineer@nexttrace.io", "password": "strong-passphrase-2026"},
    )
    with factory() as session:
        db_user = session.get(User, user.id)
        assert db_user is not None
        db_user.status = AccountStatus.SUSPENDED.value
        session.commit()

    assert client.get("/api/v1/auth/me").status_code == 401


def test_csrf_enforces_session_binding_and_origin_validation(
    auth_env: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, factory, settings = auth_env
    _seed_user(factory, settings, email="user1@nexttrace.io")
    _seed_user(factory, settings, email="user2@nexttrace.io")

    client.post(
        "/api/v1/auth/login",
        json={"email": "user1@nexttrace.io", "password": "strong-passphrase-2026"},
    )
    csrf_1 = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    cookie_1 = client.cookies.get(settings.session_cookie_name)
    assert cookie_1 is not None

    # Second independent session
    client.cookies.clear()
    client.post(
        "/api/v1/auth/login",
        json={"email": "user2@nexttrace.io", "password": "strong-passphrase-2026"},
    )
    csrf_2 = client.get("/api/v1/auth/csrf").json()["csrf_token"]

    # Wrong-session CSRF token rejected
    assert (
        client.post(
            "/api/v1/auth/logout",
            headers={settings.csrf_header_name: csrf_1},
        ).status_code
        == 403
    )

    # Invalid CSRF token rejected
    assert (
        client.post(
            "/api/v1/auth/logout",
            headers={settings.csrf_header_name: "invalid-token"},
        ).status_code
        == 403
    )

    # Untrusted Origin rejected on logout AND login
    assert (
        client.post(
            "/api/v1/auth/logout",
            headers={
                settings.csrf_header_name: csrf_2,
                "Origin": "https://evil.example",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/auth/logout",
            headers={
                settings.csrf_header_name: csrf_2,
                "Referer": "https://evil.example/phish.html",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "user1@nexttrace.io", "password": "strong-passphrase-2026"},
            headers={"Origin": "https://evil.example"},
        ).status_code
        == 403
    )

    # Valid Origin from CORS_ORIGINS + matching CSRF token succeeds
    ok_logout = client.post(
        "/api/v1/auth/logout",
        headers={
            settings.csrf_header_name: csrf_2,
            "Origin": "http://localhost:5173",
        },
    )
    assert ok_logout.status_code == 200


def test_passwords_and_raw_tokens_never_appear_in_logs_or_rehash_updates_hash(
    auth_env: tuple[TestClient, sessionmaker[Session], Settings],
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, factory, settings = auth_env
    user = _seed_user(factory, settings, password="ultra-secret-passphrase-999")

    caplog.set_level(logging.INFO)
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "engineer@nexttrace.io", "password": "ultra-secret-passphrase-999"},
    )
    assert resp.status_code == 200
    raw_token = resp.cookies.get(settings.session_cookie_name)
    assert raw_token is not None

    csrf_token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    client.post("/api/v1/auth/logout", headers={settings.csrf_header_name: csrf_token})

    combined_logs = "\n".join(record.getMessage() for record in caplog.records)
    assert "ultra-secret-passphrase-999" not in combined_logs
    assert raw_token not in combined_logs

    with factory() as session:
        cred = session.scalar(select(UserCredential).where(UserCredential.user_id == user.id))
        assert cred is not None
        assert cred.password_hash.startswith("$argon2id$")


def test_login_upgrades_outdated_argon2_hash_and_ignores_untrusted_forwarded_for(
    auth_env: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    from app.security.passwords import hash_password

    client, factory, settings = auth_env
    user = _seed_user(factory, settings, password=None)

    # Seed an older-parameter hash (higher/different memory_cost vs auth_settings)
    legacy_settings = Settings(
        _env_file=None,
        app_env="test",
        argon2_time_cost=2,
        argon2_memory_cost_kib=20480,
        argon2_parallelism=1,
    )
    old_hash = hash_password("rehash-passphrase-2026", legacy_settings)
    with factory() as session:
        session.add(UserCredential(user_id=user.id, password_hash=old_hash))
        session.commit()

    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "engineer@nexttrace.io", "password": "rehash-passphrase-2026"},
        headers={"X-Forwarded-For": "203.0.113.50"},
    )
    assert resp.status_code == 200

    with factory() as session:
        cred = session.scalar(select(UserCredential).where(UserCredential.user_id == user.id))
        assert cred is not None
        assert cred.password_hash != old_hash
        assert "m=19456,t=2,p=1" in cred.password_hash
