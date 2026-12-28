"""Local vector storage with optional FAISS acceleration."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from dependencywitness.ai.exceptions import IndexStorageError, OptionalDependencyError


@dataclass(frozen=True)
class VectorHit:
    chunk_id: str
    score: float


def _normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm <= 0:
        return [0.0 for _ in vector]
    return [value / norm for value in vector]


class LocalVectorStore:
    """Zero-dependency persisted cosine vector store for tests and small indexes."""

    def __init__(self, dimension: int) -> None:
        if dimension <= 0:
            raise IndexStorageError("Vector dimension must be positive.")
        self.dimension = dimension
        self._vectors: dict[str, list[float]] = {}

    def add(self, chunk_ids: list[str], vectors: list[list[float]]) -> None:
        if len(chunk_ids) != len(vectors):
            raise IndexStorageError("chunk_ids and vectors must have the same length.")
        for chunk_id, vector in zip(chunk_ids, vectors, strict=True):
            if len(vector) != self.dimension:
                raise IndexStorageError(
                    f"Vector dimension mismatch: expected {self.dimension}, got {len(vector)}."
                )
            self._vectors[chunk_id] = _normalize(vector)

    def delete(self, chunk_ids: list[str]) -> None:
        for chunk_id in chunk_ids:
            self._vectors.pop(chunk_id, None)

    def __len__(self) -> int:
        return len(self._vectors)

    def search(self, query_vector: list[float], top_k: int = 8) -> list[VectorHit]:
        if len(query_vector) != self.dimension:
            raise IndexStorageError(
                f"Query dimension mismatch: expected {self.dimension}, got {len(query_vector)}."
            )
        if top_k <= 0 or not self._vectors:
            return []
        q = _normalize(query_vector)
        hits = [
            VectorHit(
                chunk_id=chunk_id,
                score=sum(a * b for a, b in zip(q, vec, strict=True)),
            )
            for chunk_id, vec in self._vectors.items()
        ]
        hits.sort(key=lambda item: (-item.score, item.chunk_id))
        return hits[:top_k]

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"dimension": self.dimension, "vectors": self._vectors}
        path.write_text(
            json.dumps(payload, sort_keys=True, ensure_ascii=True), encoding="utf-8"
        )

    @classmethod
    def load(cls, path: Path) -> LocalVectorStore:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise IndexStorageError("Could not load vector store file.") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("dimension"), int):
            raise IndexStorageError("Invalid vector store payload.")
        store = cls(payload["dimension"])
        vectors = payload.get("vectors")
        if not isinstance(vectors, dict):
            raise IndexStorageError("Invalid vector store entries.")
        for chunk_id, vector in vectors.items():
            if not isinstance(chunk_id, str) or not isinstance(vector, list):
                raise IndexStorageError("Invalid vector store entry.")
            store.add([chunk_id], [[float(value) for value in vector]])
        return store


class FaissVectorStore:
    """Optional FAISS IndexFlatIP store (inner product over normalized vectors)."""

    def __init__(self, dimension: int) -> None:
        if dimension <= 0:
            raise IndexStorageError("Vector dimension must be positive.")
        try:
            import faiss
            import numpy as np
        except ImportError as exc:
            raise OptionalDependencyError(
                "faiss-cpu and numpy are required for FaissVectorStore. "
                "Run: uv sync --extra ai"
            ) from exc
        self._faiss = faiss
        self._np = np
        self.dimension = dimension
        self._index = faiss.IndexFlatIP(dimension)
        self._ids: list[str] = []

    def add(self, chunk_ids: list[str], vectors: list[list[float]]) -> None:
        if len(chunk_ids) != len(vectors):
            raise IndexStorageError("chunk_ids and vectors must have the same length.")
        if not chunk_ids:
            return
        matrix = self._np.asarray(vectors, dtype="float32")
        if matrix.ndim != 2 or matrix.shape[1] != self.dimension:
            raise IndexStorageError(
                f"Vector dimension mismatch: expected {self.dimension}."
            )
        self._faiss.normalize_L2(matrix)
        self._index.add(matrix)
        self._ids.extend(chunk_ids)

    def __len__(self) -> int:
        return len(self._ids)

    def search(self, query_vector: list[float], top_k: int = 8) -> list[VectorHit]:
        if not self._ids or top_k <= 0:
            return []
        query = self._np.asarray([query_vector], dtype="float32")
        if query.shape[1] != self.dimension:
            raise IndexStorageError(
                f"Query dimension mismatch: expected {self.dimension}."
            )
        self._faiss.normalize_L2(query)
        k = min(top_k, len(self._ids))
        scores, indices = self._index.search(query, k)
        return [
            VectorHit(chunk_id=self._ids[int(idx)], score=float(score))
            for score, idx in zip(scores[0], indices[0], strict=True)
            if 0 <= int(idx) < len(self._ids)
        ]

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self._faiss.write_index(self._index, str(directory / "vectors.faiss"))
        (directory / "ids.json").write_text(
            json.dumps({"dimension": self.dimension, "ids": self._ids}),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, directory: Path) -> FaissVectorStore:
        meta = json.loads((directory / "ids.json").read_text(encoding="utf-8"))
        store = cls(int(meta["dimension"]))
        store._index = store._faiss.read_index(str(directory / "vectors.faiss"))
        store._ids = list(meta["ids"])
        return store
