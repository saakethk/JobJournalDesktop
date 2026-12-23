"""Domain error types for the Job Journal backend."""

from __future__ import annotations


class BackendError(Exception):
    """Base exception for backend failures."""


class AIError(BackendError):
    """Raised when an AI model call, parsing, generation, or editing step fails."""

    def __init__(self, message: str, *, code: str = "ai_error", retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class AIConfigError(AIError):
    """Raised when the AI model is missing or misconfigured (never swallowed)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="ai_config", retryable=False)


class AIAuthError(AIError):
    """Raised when authentication with the AI endpoint fails (never swallowed)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="ai_auth", retryable=False)


class AIRateLimitError(AIError):
    """Raised when the AI endpoint returns a rate limit (HTTP 429)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="rate_limit", retryable=True)


class StorageError(BackendError):
    """Raised when reading, validating, or writing local files fails."""
