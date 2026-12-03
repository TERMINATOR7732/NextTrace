"""Pydantic schemas for organization memberships."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import MembershipStatus, RoleKey


class MembershipCreateInput(BaseModel):
    """Validated input for associating a customer user with an organization."""

    organization_id: uuid.UUID
    user_id: uuid.UUID
    role_key: RoleKey
    status: MembershipStatus = MembershipStatus.INVITED


class MembershipRead(BaseModel):
    """Serialized organization membership boundary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    user_id: uuid.UUID
    role_id: uuid.UUID
    status: MembershipStatus
    created_at: datetime
    updated_at: datetime
