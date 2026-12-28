"""Reciprocal Rank Fusion (RRF) hybrid retrieval combining semantic and keyword hits."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dependencywitness.ai.retrieval.filters import RetrievalFilter


@dataclass(frozen=True)
class RetrievalHit:
    chunk_id: str
    score: float
    content: str
    metadata: dict[str, Any]
    sources: tuple[str, ...]


def reciprocal_rank_fusion(
    semantic_hits: list[tuple[str, str, dict[str, Any]]],
    keyword_hits: list[tuple[str, str, dict[str, Any]]],
    *,
    k: int = 60,
    top_k: int = 8,
    retrieval_filter: RetrievalFilter | None = None,
) -> list[RetrievalHit]:
    """Fuse ranked ``(chunk_id, content, metadata)`` lists using RRF.

    Each list contributes ``1 / (k + rank)`` (1-indexed) to a chunk's score.
    ``retrieval_filter`` is enforced strictly on both lists so no future
    evidence can leak past ``cutoff_timestamp``.
    """
    scores: dict[str, float] = {}
    contents: dict[str, str] = {}
    metadatas: dict[str, dict[str, Any]] = {}
    sources: dict[str, set[str]] = {}

    for label, hits in (("semantic", semantic_hits), ("keyword", keyword_hits)):
        rank = 0
        for chunk_id, content, metadata in hits:
            if retrieval_filter is not None and not retrieval_filter.matches(metadata):
                continue
            rank += 1
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
            contents.setdefault(chunk_id, content)
            metadatas.setdefault(chunk_id, metadata)
            sources.setdefault(chunk_id, set()).add(label)

    ranked = sorted(
        scores.items(), key=lambda item: (-item[1], item[0])
    )[: max(0, top_k)]
    return [
        RetrievalHit(
            chunk_id=chunk_id,
            score=score,
            content=contents[chunk_id],
            metadata=metadatas[chunk_id],
            sources=tuple(sorted(sources[chunk_id])),
        )
        for chunk_id, score in ranked
    ]
