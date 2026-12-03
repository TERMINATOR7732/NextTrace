"""Service-layer operations for organization memberships."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.domain_errors import ConflictError, NotFoundError
from app.repositories.identity import UserRepository
from app.repositories.membership import MembershipRepository
from app.repositories.organization import OrganizationRepository
from app.repositories.role_catalog import RoleCatalogRepository
from app.schemas.membership import MembershipCreateInput, MembershipRead
from app.services.validators import validate_membership_assignment


def create_organization_membership(
    session: Session,
    data: MembershipCreateInput,
) -> MembershipRead:
    """Associate one customer user with one organization and one organization-scoped role."""
    org_repo = OrganizationRepository(session)
    user_repo = UserRepository(session)
    role_repo = RoleCatalogRepository(session)
    membership_repo = MembershipRepository(session)

    organization = org_repo.get_by_id(data.organization_id)
    if organization is None:
        raise NotFoundError("Target organization does not exist")

    user = user_repo.get_by_id(data.user_id)
    if user is None:
        raise NotFoundError("Target user does not exist")

    role = role_repo.get_role_by_key(data.role_key.value)
    if role is None:
        raise NotFoundError("Requested role does not exist in role catalog")

    validate_membership_assignment(user, role)

    if membership_repo.get_by_org_and_user(
        organization_id=organization.id,
        user_id=user.id,
    ) is not None:
        raise ConflictError("User already has a membership in this organization")

    try:
        membership = membership_repo.create(
            organization_id=organization.id,
            user_id=user.id,
            role_id=role.id,
            status=data.status.value,
        )
    except IntegrityError as exc:
        raise ConflictError("User already has a membership in this organization") from exc

    return MembershipRead.model_validate(membership)
