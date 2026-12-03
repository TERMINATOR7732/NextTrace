"""Pydantic schemas for user identity boundaries (no password or session fields)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import AccountStatus, AccountType
from app.services.validators import normalize_and_validate_email, validate_display_name


class UserCreateInput(BaseModel):
    """Validated input for creating a user identity record."""

    email: str = Field(..., min_length=3, max_length=320)
    display_name: str = Field(..., min_length=1, max_length=120)
    account_type: AccountType
    status: AccountStatus = AccountStatus.ACTIVE

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        return normalize_and_validate_email(value)

    @field_validator("display_name")
    @classmethod
    def _validate_display_name(cls, value: str) -> str:
        return validate_display_name(value, field_label="Display name")


class UserRead(BaseModel):
    """Serialized user identity boundary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    account_type: AccountType
    status: AccountStatus
    created_at: datetime
    updated_at: datetime
