"""Repository operations for OrganizationSupportGrant."""

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.support_grant import OrganizationSupportGrant


class SupportGrantRepository:
    """Persistence queries for explicit internal PSE customer-access grants."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, grant_id: uuid.UUID) -> OrganizationSupportGrant | None:
        return self._session.get(OrganizationSupportGrant, grant_id)

    def get_active_grant(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        now: datetime,
    ) -> OrganizationSupportGrant | None:
        stmt = (
            select(OrganizationSupportGrant)
            .where(
                OrganizationSupportGrant.organization_id == organization_id,
                OrganizationSupportGrant.user_id == user_id,
                OrganizationSupportGrant.revoked_at.is_(None),
                OrganizationSupportGrant.expires_at > now,
            )
            .order_by(OrganizationSupportGrant.expires_at.desc())
        )
        return self._session.scalars(stmt).first()

    def create(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        granted_by_user_id: uuid.UUID,
        reason: str,
        expires_at: datetime,
    ) -> OrganizationSupportGrant:
        grant = OrganizationSupportGrant(
            organization_id=organization_id,
            user_id=user_id,
            granted_by_user_id=granted_by_user_id,
            reason=reason,
            expires_at=expires_at,
        )
        self._session.add(grant)
        self._session.flush()
        return grant

    def revoke(
        self,
        grant: OrganizationSupportGrant,
        *,
        revoked_by_user_id: uuid.UUID,
        revoked_at: datetime,
    ) -> None:
        if grant.revoked_at is None:
            grant.revoked_at = revoked_at
            grant.revoked_by_user_id = revoked_by_user_id
            self._session.flush()
