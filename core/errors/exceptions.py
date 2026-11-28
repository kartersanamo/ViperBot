"""Application exceptions with safe user-facing messages."""
from __future__ import annotations


class UserFacingError(Exception):
    """Raised when the user should see a specific message (not a stack trace)."""

    def __init__(self, message: str, *, log_message: str | None = None):
        super().__init__(message)
        self.user_message = message
        self.log_message = log_message or message


class PermissionDenied(UserFacingError):
    def __init__(self, message: str = "You don't have permission to do that."):
        super().__init__(message)
