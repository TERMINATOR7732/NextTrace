"""Repository operations for Organization."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.organization import Organization


class OrganizationRepository:
    """Explicit persistence operations for customer organizations."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, organization_id: uuid.UUID) -> Organization | None:
        return self._session.get(Organization, organization_id)

    def get_by_slug(self, normalized_slug: str) -> Organization | None:
        stmt = select(Organization).where(Organization.slug == normalized_slug)
        return self._session.scalar(stmt)

    def create(self, *, name: str, slug: str, status: str) -> Organization:
        org = Organization(name=name, slug=slug, status=status)
        self._session.add(org)
        self._session.flush()
        return org
