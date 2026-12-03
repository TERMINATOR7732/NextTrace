"""Pydantic schemas for role catalog, permissions, and global internal-role assignments."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import RoleKey, RoleScope


class PermissionRead(BaseModel):
    """Serialized permission catalog entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key: str
    domain: str
    description: str
    created_at: datetime


class RoleRead(BaseModel):
    """Serialized role catalog entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key: str
    name: str
    description: str
    scope: RoleScope
    is_system: bool
    created_at: datetime


class GlobalRoleAssignmentInput(BaseModel):
    """Validated input for assigning a global internal role to an internal user."""

    user_id: uuid.UUID
    role_key: RoleKey
    assigned_by_user_id: uuid.UUID | None = None


class UserGlobalRoleRead(BaseModel):
    """Serialized global internal role assignment."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    role_id: uuid.UUID
    assigned_by_user_id: uuid.UUID | None
    created_at: datetime
