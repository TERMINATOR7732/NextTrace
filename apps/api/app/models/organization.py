"""Customer organization SQLAlchemy model."""

import uuid

from sqlalchemy import CheckConstraint, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import OrganizationStatus
from app.models.mixins import TimestampMixin


class Organization(TimestampMixin, Base):
    """Tenant organization entity owning customer memberships and future tenant resources."""

    __tablename__ = "organizations"
    __table_args__ = (
        CheckConstraint(
            f"status IN ('{OrganizationStatus.ACTIVE.value}', "
            f"'{OrganizationStatus.SUSPENDED.value}', '{OrganizationStatus.DISABLED.value}')",
            name="status_valid",
        ),
        CheckConstraint("slug = lower(slug)", name="slug_lowercase"),
        Index("ix_organizations_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=OrganizationStatus.ACTIVE.value,
    )

    memberships = relationship(
        "OrganizationMembership",
        back_populates="organization",
        passive_deletes=True,
    )

    @property
    def is_active(self) -> bool:
        """Return True only when the organization is active."""
        return self.status == OrganizationStatus.ACTIVE.value
