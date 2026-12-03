"""Service-layer operations for user identities and global internal-role assignments."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.domain_errors import ConflictError, NotFoundError
from app.repositories.identity import UserRepository
from app.repositories.role_catalog import RoleCatalogRepository
from app.schemas.authorization import GlobalRoleAssignmentInput, UserGlobalRoleRead
from app.schemas.identity import UserCreateInput, UserRead
from app.services.validators import validate_global_role_assignment


def create_user(session: Session, data: UserCreateInput) -> UserRead:
    """Create a canonical user identity after validating uniqueness."""
    repo = UserRepository(session)
    if repo.get_by_email(data.email) is not None:
        raise ConflictError("A user with this email address already exists")

    try:
        user = repo.create(
            email=data.email,
            display_name=data.display_name,
            account_type=data.account_type.value,
            status=data.status.value,
        )
    except IntegrityError as exc:
        raise ConflictError("A user with this email address already exists") from exc

    return UserRead.model_validate(user)


def assign_global_internal_role(
    session: Session,
    data: GlobalRoleAssignmentInput,
) -> UserGlobalRoleRead:
    """Assign a global_internal role to an internal user account."""
    user_repo = UserRepository(session)
    role_repo = RoleCatalogRepository(session)

    user = user_repo.get_by_id(data.user_id)
    if user is None:
        raise NotFoundError("Target user does not exist")

    role = role_repo.get_role_by_key(data.role_key.value)
    if role is None:
        raise NotFoundError("Requested role does not exist in role catalog")

    validate_global_role_assignment(user, role)

    if data.assigned_by_user_id is not None:
        actor = user_repo.get_by_id(data.assigned_by_user_id)
        if actor is None:
            raise NotFoundError("Assigning user does not exist")

    if user_repo.get_global_role_assignment(user.id, role.id) is not None:
        raise ConflictError("User already holds this global internal role")

    assignment = user_repo.assign_global_role(
        user_id=user.id,
        role_id=role.id,
        assigned_by_user_id=data.assigned_by_user_id,
    )
    return UserGlobalRoleRead.model_validate(assignment)
