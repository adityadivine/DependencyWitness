"""Configuration for the optional local AI, RAG, and agent engine."""
from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from dependencywitness.ai.exceptions import AIError

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_EMBEDDING_MODEL = "all-MiniLM-L6-v2"
ALLOWED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def validate_loopback_url(url: str) -> str:
    """Ensure a local service URL targets only the loopback interface."""
    if not isinstance(url, str) or not url.strip():
        raise AIError("Local AI endpoint URL must be a non-empty string.")
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise AIError("Local AI endpoint URL must use http or https.")
    if parsed.username or parsed.password:
        raise AIError("Local AI endpoint URL must not contain credentials.")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_LOOPBACK_HOSTS:
        try:
            addr = ipaddress.ip_address(host)
        except ValueError as exc:
            raise AIError(
                "Local AI endpoint URL must bind to the loopback interface."
            ) from exc
        if not addr.is_loopback:
            raise AIError(
                "Local AI endpoint URL must bind to the loopback interface."
            )
    return url.strip().rstrip("/")


@dataclass(frozen=True)
class AIConfig:
    """Bounded, privacy-first defaults for optional local AI features."""

    ollama_base_url: str = DEFAULT_OLLAMA_URL
    chat_model: str | None = None
    embedding_model: str = DEFAULT_EMBEDDING_MODEL
    index_dir: Path = Path(".dependencywitness-ai")
    retrieved_chunks: int = 8
    max_candidates: int = 30
    agent_iterations: int = 6
    max_tool_calls: int = 12
    concurrent_investigations: int = 1
    investigation_timeout_seconds: int = 180
    embedding_batch_size: int = 32
    max_indexed_chunks: int = 10_000
    request_timeout_seconds: int = 30
    max_response_bytes: int = 4 * 1024 * 1024
    allow_model_download: bool = False
    telemetry_enabled: bool = False

    def __post_init__(self) -> None:
        normalized = validate_loopback_url(self.ollama_base_url)
        object.__setattr__(self, "ollama_base_url", normalized)
        if self.telemetry_enabled:
            raise AIError("External AI telemetry is disabled by policy.")
        if not 1 <= self.retrieved_chunks <= 50:
            raise AIError("retrieved_chunks must be between 1 and 50.")
        if not self.retrieved_chunks <= self.max_candidates <= 200:
            raise AIError(
                "max_candidates must be between retrieved_chunks and 200."
            )
        if not 1 <= self.agent_iterations <= 20:
            raise AIError("agent_iterations must be between 1 and 20.")
        if not 1 <= self.max_tool_calls <= 50:
            raise AIError("max_tool_calls must be between 1 and 50.")
        if self.concurrent_investigations != 1:
            raise AIError("Only one concurrent AI investigation is permitted.")
        if not 5 <= self.investigation_timeout_seconds <= 600:
            raise AIError(
                "investigation_timeout_seconds must be between 5 and 600."
            )
        if not 1 <= self.embedding_batch_size <= 256:
            raise AIError("embedding_batch_size must be between 1 and 256.")
        if not 1 <= self.max_indexed_chunks <= 100_000:
            raise AIError("max_indexed_chunks must be between 1 and 100000.")
        if not 1 <= self.request_timeout_seconds <= 300:
            raise AIError("request_timeout_seconds must be between 1 and 300.")
        if not 1024 <= self.max_response_bytes <= 16 * 1024 * 1024:
            raise AIError("max_response_bytes must be between 1 KiB and 16 MiB.")

    @classmethod
    def from_env(cls) -> AIConfig:
        """Build configuration from explicit DW_AI_* environment overrides."""
        base_url = os.environ.get("DW_AI_OLLAMA_URL", DEFAULT_OLLAMA_URL)
        chat_model = os.environ.get("DW_AI_CHAT_MODEL") or None
        embedding_model = os.environ.get(
            "DW_AI_EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL
        )
        index_dir = Path(
            os.environ.get("DW_AI_INDEX_DIR", ".dependencywitness-ai")
        )
        allow_download = os.environ.get("DW_AI_ALLOW_MODEL_DOWNLOAD", "") == "1"
        return cls(
            ollama_base_url=base_url,
            chat_model=chat_model,
            embedding_model=embedding_model,
            index_dir=index_dir,
            allow_model_download=allow_download,
        )
