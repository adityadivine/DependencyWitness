"""Strictly read-only evidence tools for bounded agentic investigations."""
from __future__ import annotations

from typing import Any

from dependencywitness.ai.indexing.index_manager import IndexManager
from dependencywitness.ai.retrieval.filters import RetrievalFilter
from dependencywitness.ai.retrieval.hybrid import RetrievalHit


def serialize_hit(hit: RetrievalHit) -> dict[str, Any]:
    return {
        "chunk_id": hit.chunk_id,
        "score": hit.score,
        "content": hit.content,
        "metadata": dict(hit.metadata),
        "sources": list(hit.sources),
    }


def deserialize_hit(item: dict[str, Any]) -> RetrievalHit:
    return RetrievalHit(
        chunk_id=str(item["chunk_id"]),
        score=float(item.get("score", 0.0)),
        content=str(item.get("content", "")),
        metadata=dict(item.get("metadata") or {}),
        sources=tuple(str(s) for s in (item.get("sources") or ())),
    )


def search_evidence_tool(
    manager: IndexManager,
    index_id: str,
    query: str,
    *,
    top_k: int = 8,
    max_candidates: int = 30,
    source_type: str | None = None,
    repository_id: str | None = None,
    cutoff_timestamp: str | None = None,
) -> list[RetrievalHit]:
    """Read-only hybrid search over an existing local evidence index."""
    retrieval_filter = RetrievalFilter(
        source_type=source_type,
        repository_id=repository_id,
        cutoff_timestamp=cutoff_timestamp,
    )
    return manager.search(
        index_id,
        query,
        top_k=top_k,
        max_candidates=max_candidates,
        retrieval_filter=retrieval_filter,
    )
