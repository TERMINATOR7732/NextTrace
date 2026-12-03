"""User identity SQLAlchemy model (no password or auth state in M01.1)."""

import uuid

from sqlalchemy import CheckConstraint, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import AccountStatus, AccountType
from app.models.mixins import TimestampMixin


class User(TimestampMixin, Base):
    """Canonical user identity for internal staff and external customer accounts."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            f"account_type IN ('{AccountType.INTERNAL.value}', '{AccountType.CUSTOMER.value}')",
            name="account_type_valid",
        ),
        CheckConstraint(
            f"status IN ('{AccountStatus.ACTIVE.value}', "
            f"'{AccountStatus.SUSPENDED.value}', '{AccountStatus.DISABLED.value}')",
            name="status_valid",
        ),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        Index("ix_users_account_type_status", "account_type", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    account_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=AccountStatus.ACTIVE.value,
    )

    memberships = relationship(
        "OrganizationMembership",
        back_populates="user",
        passive_deletes=True,
    )
    global_roles = relationship(
        "UserGlobalRole",
        foreign_keys="UserGlobalRole.user_id",
        back_populates="user",
        passive_deletes=True,
    )
    credential = relationship(
        "UserCredential",
        back_populates="user",
        uselist=False,
        passive_deletes=True,
    )
    sessions = relationship(
        "UserSession",
        back_populates="user",
        passive_deletes=True,
    )

    @property
    def is_active(self) -> bool:
        """Return True only when the user account is active and eligible for future auth."""
        return self.status == AccountStatus.ACTIVE.value
