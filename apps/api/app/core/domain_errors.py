"""Domain-level validation and integrity exceptions (transport-agnostic)."""


class DomainError(Exception):
    """Base class for domain validation and invariant failures."""


class DomainValidationError(DomainError):
    """Raised when input format or business rule validation fails."""


class ConflictError(DomainError):
    """Raised when creating or updating an entity violates uniqueness."""


class NotFoundError(DomainError):
    """Raised when a referenced entity does not exist."""


class RoleScopeViolationError(DomainValidationError):
    """Raised when a role assignment violates account-type or role-scope boundaries."""
