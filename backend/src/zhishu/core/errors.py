class ZhishuError(Exception):
    """Base exception for controlled application errors."""


class NotFoundError(ZhishuError):
    """Raised when a requested entity does not exist."""


class ExternalProviderError(ZhishuError):
    """Raised when an external provider returns a controlled failure."""

