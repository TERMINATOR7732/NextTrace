"""Schemas for liveness and readiness foundation endpoints."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Process liveness response (does not expose config, paths, or credentials)."""

    status: Literal["ok"]
    service: str


class DependencyStatus(BaseModel):
    """Readiness state of a single critical backend dependency."""

    status: Literal["ok", "not_configured", "unavailable"]


class ReadinessDependencies(BaseModel):
    """Critical dependencies checked before reporting API readiness."""

    database: DependencyStatus


class ReadinessResponse(BaseModel):
    """Service readiness response."""

    status: Literal["ready", "not_ready"]
    service: str
    dependencies: ReadinessDependencies
