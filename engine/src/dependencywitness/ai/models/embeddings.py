"""Local embedding generation abstractions with explicit download gating."""
from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol

from dependencywitness.ai.exceptions import (
    ModelDownloadDisallowedError,
    OptionalDependencyError,
)

_TOKEN = re.compile(r"[a-z0-9_./:-]+")


class EmbeddingProvider(Protocol):
    model_name: str
    dimension: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class SentenceTransformerEmbeddings:
    """Lazy wrapper around ``sentence-transformers`` with opt-in downloads."""

    def __init__(
        self,
        model_name: str = "all-MiniLM-L6-v2",
        *,
        allow_download: bool = False,
        batch_size: int = 32,
    ) -> None:
        self.model_name = model_name
        self.allow_download = allow_download
        self.batch_size = batch_size
        self._model = None
        self.dimension = 384 if model_name == "all-MiniLM-L6-v2" else 0

    def _load(self):
        if self._model is not None:
            return self._model
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise OptionalDependencyError(
                "sentence-transformers is not installed. Run: uv sync --extra ai"
            ) from exc
        if not self.allow_download:
            raise ModelDownloadDisallowedError(
                "Downloading embedding models requires explicit user approval "
                "(allow_model_download=True or DW_AI_ALLOW_MODEL_DOWNLOAD=1)."
            )
        model = SentenceTransformer(self.model_name)
        self.dimension = int(model.get_sentence_embedding_dimension())
        self._model = model
        return model

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load()
        vectors = model.encode(
            texts,
            batch_size=self.batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [[float(value) for value in row] for row in vectors]


class LocalHashEmbeddings:
    """Deterministic zero-dependency hash vectorizer for offline tests only.

    This is NOT a semantic neural embedding model and must never be presented
    as equivalent to Sentence Transformers.
    """

    def __init__(self, dimension: int = 64) -> None:
        self.model_name = f"local-hash-{dimension}"
        self.dimension = dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        results: list[list[float]] = []
        for text in texts:
            vector = [0.0] * self.dimension
            for token in _TOKEN.findall(text.lower()):
                digest = hashlib.sha256(token.encode("utf-8")).digest()
                index = int.from_bytes(digest[:4], "big") % self.dimension
                sign = 1.0 if digest[4] % 2 == 0 else -1.0
                vector[index] += sign
            norm = math.sqrt(sum(value * value for value in vector))
            if norm > 0:
                vector = [value / norm for value in vector]
            results.append(vector)
        return results
