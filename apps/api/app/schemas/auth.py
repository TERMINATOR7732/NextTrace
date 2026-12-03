"""Pydantic schemas for authentication, session context, and CSRF boundaries."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.domain_errors import DomainValidationError
from app.models.enums import AccountStatus, AccountType, RoleKey
from app.services.validators import normalize_and_validate_email


class LoginRequest(BaseModel):
    """Credentials payload for POST /api/v1/auth/login."""

    email: str = Field(..., min_length=3, max_length=320)
    password: str = Field(..., min_length=1, max_length=1024)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        try:
            return normalize_and_validate_email(value)
        except DomainValidationError as exc:
            raise ValueError(str(exc)) from exc


class UserOrganizationSummary(BaseModel):
    """Active organization membership summary for authenticated customer users."""

    id: uuid.UUID
    name: str
    slug: str
    role_key: RoleKey


class SupportOrganizationSummary(BaseModel):
    """Active support-grant organization summary for internal support personnel."""

    id: uuid.UUID
    name: str
    slug: str
    expires_at: datetime


class AuthenticatedUserResponse(BaseModel):
    """Minimal authenticated user representation returned by auth endpoints."""

    id: uuid.UUID
    email: str
    display_name: str
    account_type: AccountType
    status: AccountStatus
    organizations: list[UserOrganizationSummary] = Field(default_factory=list)
    global_roles: list[RoleKey] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)
    support_organizations: list[SupportOrganizationSummary] = Field(default_factory=list)


class CsrfTokenResponse(BaseModel):
    """Session-bound CSRF token payload for browser clients."""

    csrf_token: str
    header_name: str


class LogoutResponse(BaseModel):
    """Deterministic logout confirmation."""

    status: Literal["logged_out"]
