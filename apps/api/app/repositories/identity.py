"""Repository operations for User and UserGlobalRole."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.role import Role, UserGlobalRole
from app.models.user import User


class UserRepository:
    """Explicit persistence operations for user identities and global internal roles."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self._session.get(User, user_id)

    def get_by_email(self, normalized_email: str) -> User | None:
        stmt = select(User).where(User.email == normalized_email)
        return self._session.scalar(stmt)

    def create(
        self,
        *,
        email: str,
        display_name: str,
        account_type: str,
        status: str,
    ) -> User:
        user = User(
            email=email,
            display_name=display_name,
            account_type=account_type,
            status=status,
        )
        self._session.add(user)
        self._session.flush()
        return user

    def get_global_role_assignment(
        self,
        user_id: uuid.UUID,
        role_id: uuid.UUID,
    ) -> UserGlobalRole | None:
        stmt = select(UserGlobalRole).where(
            UserGlobalRole.user_id == user_id,
            UserGlobalRole.role_id == role_id,
        )
        return self._session.scalar(stmt)

    def assign_global_role(
        self,
        *,
        user_id: uuid.UUID,
        role_id: uuid.UUID,
        assigned_by_user_id: uuid.UUID | None = None,
    ) -> UserGlobalRole:
        assignment = UserGlobalRole(
            user_id=user_id,
            role_id=role_id,
            assigned_by_user_id=assigned_by_user_id,
        )
        self._session.add(assignment)
        self._session.flush()
        return assignment

    def list_global_roles(self, user_id: uuid.UUID) -> list[Role]:
        stmt = (
            select(Role)
            .join(UserGlobalRole, UserGlobalRole.role_id == Role.id)
            .where(UserGlobalRole.user_id == user_id)
            .order_by(Role.key)
        )
        return list(self._session.scalars(stmt).all())
