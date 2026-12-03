"""Repository operations for Role, Permission, and RolePermission."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.permission import Permission
from app.models.role import Role, RolePermission


class RoleCatalogRepository:
    """Persistence queries for normalized roles and permissions."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_role_by_key(self, key: str) -> Role | None:
        stmt = select(Role).where(Role.key == key)
        return self._session.scalar(stmt)

    def get_permission_by_key(self, key: str) -> Permission | None:
        stmt = select(Permission).where(Permission.key == key)
        return self._session.scalar(stmt)

    def list_roles(self) -> list[Role]:
        return list(self._session.scalars(select(Role).order_by(Role.key)).all())

    def list_permissions(self) -> list[Permission]:
        return list(self._session.scalars(select(Permission).order_by(Permission.key)).all())

    def list_permissions_for_role(self, role_id: uuid.UUID) -> list[Permission]:
        stmt = (
            select(Permission)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == role_id)
            .order_by(Permission.key)
        )
        return list(self._session.scalars(stmt).all())
