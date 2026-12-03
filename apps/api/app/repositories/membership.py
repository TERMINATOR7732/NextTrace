"""Repository operations for OrganizationMembership."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.membership import OrganizationMembership


class MembershipRepository:
    """Explicit organization-scoped persistence operations for memberships."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id_in_organization(
        self,
        *,
        organization_id: uuid.UUID,
        membership_id: uuid.UUID,
    ) -> OrganizationMembership | None:
        stmt = select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.id == membership_id,
        )
        return self._session.scalar(stmt)

    def get_by_org_and_user(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> OrganizationMembership | None:
        stmt = select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == user_id,
        )
        return self._session.scalar(stmt)

    def list_for_organization(self, organization_id: uuid.UUID) -> list[OrganizationMembership]:
        stmt = (
            select(OrganizationMembership)
            .where(OrganizationMembership.organization_id == organization_id)
            .order_by(OrganizationMembership.created_at)
        )
        return list(self._session.scalars(stmt).all())

    def list_for_user(self, user_id: uuid.UUID) -> list[OrganizationMembership]:
        stmt = (
            select(OrganizationMembership)
            .where(OrganizationMembership.user_id == user_id)
            .order_by(OrganizationMembership.created_at)
        )
        return list(self._session.scalars(stmt).all())

    def create(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        role_id: uuid.UUID,
        status: str,
    ) -> OrganizationMembership:
        membership = OrganizationMembership(
            organization_id=organization_id,
            user_id=user_id,
            role_id=role_id,
            status=status,
        )
        self._session.add(membership)
        self._session.flush()
        return membership
