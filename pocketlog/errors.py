class PocketLogError(Exception):
    """Base class for expected application errors."""


class ValidationError(PocketLogError):
    """Raised when user supplied data is invalid."""


class NotFoundError(ValidationError):
    """Raised when a requested record does not exist."""
