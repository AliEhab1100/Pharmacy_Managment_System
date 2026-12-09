"""Custom exceptions for pharmacy business logic and validation."""


class ValidationError(ValueError):
    """Raised when user input fails validation rules."""


class BusinessRuleError(RuntimeError):
    """Raised when an operation violates a pharmacy business rule."""


class NotFoundError(LookupError):
    """Raised when a requested entity does not exist."""
