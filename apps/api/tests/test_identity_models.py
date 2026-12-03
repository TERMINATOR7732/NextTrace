"""Unit tests for User and Organization models, normalization, and status semantics."""

from collections.abc import Iterator
from datetime import UTC

import app.models  # noqa: F401
import pytest
from app.core.domain_errors import ConflictError, DomainValidationError
from app.database.base import Base
from app.models.enums import AccountStatus, AccountType, OrganizationStatus
from app.models.organization import Organization
from app.models.user import User
from app.schemas.identity import UserCreateInput
from app.schemas.organization import OrganizationCreateInput
from app.services.identity import create_user
from app.services.organization import create_organization
from app.services.validators import (
    is_organization_active,
    is_user_active,
    normalize_and_validate_email,
    normalize_and_validate_slug,
)
from pydantic import ValidationError
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker


@pytest.fixture
def db_session() -> Iterator[Session]:
    """Provide an isolated in-memory SQLite session with FK enforcement for unit tests."""
    engine: Engine = create_engine("sqlite+pysqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fk(dbapi_conn: object, _record: object) -> None:
        cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with factory() as session:
        yield session
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_create_user_normalizes_email_and_sets_timestamps(db_session: Session) -> None:
    created = create_user(
        db_session,
        UserCreateInput(
            email="  Alice.Smith@Example.COM ",
            display_name="  Alice   Smith  ",
            account_type=AccountType.CUSTOMER,
        ),
    )
    assert created.email == "alice.smith@example.com"
    assert created.display_name == "Alice Smith"
    assert created.account_type == AccountType.CUSTOMER
    assert created.status == AccountStatus.ACTIVE
    assert created.created_at.tzinfo is not None or created.created_at.replace(tzinfo=UTC)


def test_duplicate_email_is_rejected_case_insensitively(db_session: Session) -> None:
    create_user(
        db_session,
        UserCreateInput(
            email="ops@nexttrace.io",
            display_name="Ops One",
            account_type=AccountType.INTERNAL,
        ),
    )
    with pytest.raises(ConflictError):
        create_user(
            db_session,
            UserCreateInput(
                email="OPS@NextTrace.IO",
                display_name="Ops Duplicate",
                account_type=AccountType.INTERNAL,
            ),
        )


@pytest.mark.parametrize(
    "bad_email",
    ["", "   ", "not-an-email", "a@b", "user..name@example.com", "user @example.com"],
)
def test_invalid_email_is_rejected(bad_email: str) -> None:
    with pytest.raises(DomainValidationError):
        normalize_and_validate_email(bad_email)


def test_user_account_type_and_status_validation() -> None:
    with pytest.raises(ValidationError):
        UserCreateInput(
            email="user@example.com",
            display_name="Test",
            account_type="partner",  # type: ignore[arg-type]
        )

    active_user = User(
        email="a@example.com",
        display_name="A",
        account_type=AccountType.CUSTOMER.value,
        status=AccountStatus.ACTIVE.value,
    )
    suspended_user = User(
        email="b@example.com",
        display_name="B",
        account_type=AccountType.CUSTOMER.value,
        status=AccountStatus.SUSPENDED.value,
    )
    disabled_user = User(
        email="c@example.com",
        display_name="C",
        account_type=AccountType.CUSTOMER.value,
        status=AccountStatus.DISABLED.value,
    )
    assert is_user_active(active_user) is True
    assert is_user_active(suspended_user) is False
    assert is_user_active(disabled_user) is False


def test_create_organization_normalizes_slug_and_rejects_duplicates(db_session: Session) -> None:
    org = create_organization(
        db_session,
        OrganizationCreateInput(name="  Acme   Corp ", slug="  ACME-Corp "),
    )
    assert org.name == "Acme Corp"
    assert org.slug == "acme-corp"
    assert org.status == OrganizationStatus.ACTIVE

    with pytest.raises(ConflictError):
        create_organization(
            db_session,
            OrganizationCreateInput(name="Acme Duplicate", slug="acme-corp"),
        )


@pytest.mark.parametrize(
    "bad_slug",
    ["a", "-acme", "acme-", "acme--corp", "acme_corp", "acme corp"],
)
def test_invalid_organization_slug_is_rejected(bad_slug: str) -> None:
    with pytest.raises(DomainValidationError):
        normalize_and_validate_slug(bad_slug)


def test_organization_status_semantics() -> None:
    active_org = Organization(
        name="Active",
        slug="active-org",
        status=OrganizationStatus.ACTIVE.value,
    )
    suspended_org = Organization(
        name="Susp",
        slug="susp-org",
        status=OrganizationStatus.SUSPENDED.value,
    )
    assert is_organization_active(active_org) is True
    assert is_organization_active(suspended_org) is False
