"""Machine-readable exception hierarchy for optional AI components."""
from __future__ import annotations


class AIError(RuntimeError):
    """Base error for optional local AI operations."""


class OptionalDependencyError(AIError):
    """Raised when an optional AI dependency group package is not installed."""


class ProviderUnavailableError(AIError):
    """Raised when the configured local inference server cannot be reached."""


class ModelDownloadDisallowedError(AIError):
    """Raised when a model download would occur without explicit user approval."""


class IndexStorageError(AIError):
    """Raised when local index metadata or vector storage fails validation."""
