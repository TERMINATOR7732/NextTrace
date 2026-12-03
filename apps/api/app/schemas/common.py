"""Common API envelope schemas."""

from pydantic import BaseModel, Field


class ApiErrorDetail(BaseModel):
    """Structured error payload returned for HTTP and validation failures."""

    code: str = Field(..., description="Machine-readable error code")
    message: str = Field(..., description="Human-readable safe error summary")
    correlation_id: str | None = Field(
        default=None,
        description="Request correlation identifier for log tracing",
    )


class ApiErrorResponse(BaseModel):
    """Consistent top-level error envelope."""

    error: ApiErrorDetail
