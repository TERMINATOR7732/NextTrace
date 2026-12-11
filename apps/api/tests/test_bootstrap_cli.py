"""Tests for Platform Admin bootstrap and local demo-data provisioning."""

import secrets

import pytest
from app.core.config import Settings
from app.core.domain_errors import ConflictError, DomainValidationError
from app.database.base import Base
from app.models.auth import AuthAuditEvent, UserCredential
from app.models.enums import AuthEventType, RoleKey
from app.models.role import Role, UserGlobalRole
from app.models.user import User
from app.security.passwords import verify_password
from app.services.auth import authenticate_with_password
from app.services.bootstrap import bootstrap_platform_admin, seed_local_demo_data
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker


def _sqlite_session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return factory()


def test_bootstrap_platform_admin_and_duplicate_prevention() -> None:
    session = _sqlite_session()
    settings = Settings(app_env="development", session_cookie_secure=False)

    res = bootstrap_platform_admin(
        session,
        email="admin@nexttrace.local",
        password=None,
        display_name="Local Super Admin",
        settings=settings,
        allow_generate_password=True,
    )
    session.commit()

    assert res.email == "admin@nexttrace.local"
    assert res.generated_password is not None
    assert len(res.generated_password) >= 12

    user = session.scalar(select(User).where(User.id == res.user_id))
    assert user is not None
    cred = session.scalar(select(UserCredential).where(UserCredential.user_id == res.user_id))
    assert cred is not None
    assert cred.password_hash.startswith("$argon2id$")
    valid, _ = verify_password(cred.password_hash, res.generated_password, settings)
    assert valid is True

    role_link = session.scalar(
        select(UserGlobalRole)
        .join(Role, Role.id == UserGlobalRole.role_id)
        .where(UserGlobalRole.user_id == res.user_id, Role.key == RoleKey.PLATFORM_ADMIN.value)
    )
    assert role_link is not None

    audit = session.scalar(
        select(AuthAuditEvent).where(
            AuthAuditEvent.user_id == res.user_id,
            AuthAuditEvent.event_type == AuthEventType.PLATFORM_ADMIN_BOOTSTRAPPED.value,
        )
    )
    assert audit is not None

    login_result = authenticate_with_password(
        session,
        normalized_email="admin@nexttrace.local",
        plain_password=res.generated_password,
        settings=settings,
        client_ip="127.0.0.1",
        user_agent="pytest",
        prior_raw_session_token=None,
    )
    assert login_result.user.email == "admin@nexttrace.local"
    assert RoleKey.PLATFORM_ADMIN.value in login_result.user.global_roles

    # Duplicate bootstrap must be refused even with a different email
    with pytest.raises(ConflictError):
        bootstrap_platform_admin(
            session,
            email="second.admin@nexttrace.local",
            password="AnotherStrongPassword123!",
            settings=settings,
        )


def test_bootstrap_rejects_invalid_email_and_prod_auto_generate() -> None:
    session = _sqlite_session()
    dev_settings = Settings(app_env="development", session_cookie_secure=False)
    prod_settings = Settings(
        app_env="production",
        database_url="postgresql+psycopg://user:pass@db.example.com:5432/nexttrace",
        cors_origins="https://app.example.com",
        auth_csrf_secret=secrets.token_urlsafe(32),
        session_cookie_secure=True,
    )

    with pytest.raises(DomainValidationError):
        bootstrap_platform_admin(
            session,
            email="not-an-email",
            password="StrongPassword123!",
            settings=dev_settings,
        )

    with pytest.raises(DomainValidationError):
        bootstrap_platform_admin(
            session,
            email="admin@example.com",
            password=None,
            settings=prod_settings,
            allow_generate_password=True,
        )


def test_seed_local_demo_data_provisions_roles_and_records() -> None:
    session = _sqlite_session()
    settings = Settings(app_env="development", session_cookie_secure=False)

    admin = bootstrap_platform_admin(
        session,
        email="admin@nexttrace.local",
        password=None,
        settings=settings,
        allow_generate_password=True,
    )
    demo = seed_local_demo_data(session, admin_user_id=admin.user_id, settings=settings)
    session.commit()

    assert demo.organization_slug == "acme-corp"
    assert len(demo.accounts) == 4
    assert len(demo.ticket_references) == 2
    assert demo.incident_reference.startswith("INC-")
    assert demo.problem_reference.startswith("PRB-")
    assert len(demo.article_references) == 2
