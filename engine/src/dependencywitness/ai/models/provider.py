"""Provider-agnostic local LLM abstractions."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class ModelInfo:
    name: str
    size_bytes: int | None = None
    digest: str | None = None
    modified_at: str | None = None
    family: str | None = None
    parameter_size: str | None = None
    quantization_level: str | None = None


@dataclass(frozen=True)
class GenerationRequest:
    model: str
    prompt: str
    system: str | None = None
    temperature: float = 0.0
    max_tokens: int = 1024
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class GenerationResponse:
    model: str
    text: str
    done_reason: str | None = None
    prompt_eval_count: int | None = None
    eval_count: int | None = None


class LLMProvider(Protocol):
    name: str

    def is_available(self) -> bool: ...

    def list_models(self) -> list[ModelInfo]: ...

    def generate(self, request: GenerationRequest) -> GenerationResponse: ...
