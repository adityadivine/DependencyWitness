"""Optional local AI, RAG, and agentic investigation foundation (M10+).

All deterministic DependencyWitness analysis features remain fully usable
without installing the optional ``ai`` extra or running a local LLM server.
"""
from dependencywitness.ai.config import AIConfig
from dependencywitness.ai.exceptions import (
    AIError,
    IndexStorageError,
    ModelDownloadDisallowedError,
    OptionalDependencyError,
    ProviderUnavailableError,
)

__all__ = [
    "AIConfig",
    "AIError",
    "IndexStorageError",
    "ModelDownloadDisallowedError",
    "OptionalDependencyError",
    "ProviderUnavailableError",
]
