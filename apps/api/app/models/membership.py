"""Organization membership SQLAlchemy model linking customer users to organizations."""

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import MembershipStatus
from app.models.mixins import TimestampMixin


class OrganizationMembership(TimestampMixin, Base):
    """Connects one customer user to one organization with a single organization-scoped role."""

    __tablename__ = "organization_memberships"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_org_memberships_org_user"),
        CheckConstraint(
            f"status IN ('{MembershipStatus.INVITED.value}', '{MembershipStatus.ACTIVE.value}', "
            f"'{MembershipStatus.SUSPENDED.value}', '{MembershipStatus.REMOVED.value}')",
            name="status_valid",
        ),
        Index("ix_org_memberships_org_status", "organization_id", "status"),
        Index("ix_org_memberships_user_status", "user_id", "status"),
        Index("ix_org_memberships_role_id", "role_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("roles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=MembershipStatus.INVITED.value,
    )

    organization = relationship("Organization", back_populates="memberships")
    user = relationship("User", back_populates="memberships")
    role = relationship("Role")

    @property
    def is_active(self) -> bool:
        """Return True only when the membership itself is active."""
        return self.status == MembershipStatus.ACTIVE.value
