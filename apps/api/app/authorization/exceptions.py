"""Authorization-specific exceptions with safe public error messages."""


class AuthorizationError(Exception):
    """Raised when an authenticated subject lacks required roles, membership, or permissions."""

    def __init__(
        self,
        *,
        public_message: str = "Insufficient permissions",
        audit_reason: str = "authorization_denied",
    ) -> None:
        super().__init__(public_message)
        self.public_message = public_message
        self.audit_reason = audit_reason
