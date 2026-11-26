"""Domain exceptions decoupled from HTTP and MCP transport layers."""


class DomainError(Exception):
    """Base error for all application service failures."""

    def __init__(self, message: str, code: str = "DOMAIN_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class NotFoundError(DomainError):
    """Raised when a requested resource does not exist for the active user."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="NOT_FOUND")


class ValidationError(DomainError):
    """Raised when input data violates domain invariants."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="VALIDATION_ERROR")


class ConflictError(DomainError):
    """Raised when a state transition or integrity gate rule blocks an action."""

    def __init__(self, message: str, code: str = "CONFLICT") -> None:
        super().__init__(message, code=code)


class StaleVersionError(ConflictError):
    """Raised when a proposal targets an outdated commitment version."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="STALE_VERSION")
