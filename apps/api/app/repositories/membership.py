"""Repository operations for OrganizationMembership."""

import uuid

from sqlalchemy import select

from app.models.membership import OrganizationMembership
from app.repositories.tenancy import TenantScopedRepository
from app.tenancy.models import TenantContext


class MembershipRepository(TenantScopedRepository):
    """Explicit organization-scoped persistence operations for memberships."""

    def get_by_id_for_tenant(
        self,
        tenant_context: TenantContext,
        membership_id: uuid.UUID,
    ) -> OrganizationMembership | None:
        """Fetch one membership strictly scoped to the verified TenantContext."""
        tenant_id = self.require_tenant_id(tenant_context)
        stmt = select(OrganizationMembership).where(
            OrganizationMembership.organization_id == tenant_id,
            OrganizationMembership.id == membership_id,
        )
        return self._session.scalar(stmt)

    def list_for_tenant(self, tenant_context: TenantContext) -> list[OrganizationMembership]:
        """List memberships strictly scoped to the verified TenantContext."""
        tenant_id = self.require_tenant_id(tenant_context)
        stmt = (
            select(OrganizationMembership)
            .where(OrganizationMembership.organization_id == tenant_id)
            .order_by(OrganizationMembership.created_at)
        )
        return list(self._session.scalars(stmt).all())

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
