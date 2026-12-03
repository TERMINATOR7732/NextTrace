"""Service-layer operations for customer organizations."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.domain_errors import ConflictError
from app.repositories.organization import OrganizationRepository
from app.schemas.organization import OrganizationCreateInput, OrganizationRead


def create_organization(session: Session, data: OrganizationCreateInput) -> OrganizationRead:
    """Create a customer organization after validating slug uniqueness."""
    repo = OrganizationRepository(session)
    if repo.get_by_slug(data.slug) is not None:
        raise ConflictError("An organization with this slug already exists")

    try:
        org = repo.create(
            name=data.name,
            slug=data.slug,
            status=data.status.value,
        )
    except IntegrityError as exc:
        raise ConflictError("An organization with this slug already exists") from exc

    return OrganizationRead.model_validate(org)
