"""Deterministic local AI/RAG evaluation metrics (no paid judge APIs required)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dependencywitness.ai.indexing.index_manager import IndexManager
from dependencywitness.ai.retrieval.filters import RetrievalFilter


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    query: str
    expected_doc_ids: tuple[str, ...]
    forbidden_doc_ids: tuple[str, ...] = ()
    cutoff_timestamp: str | None = None
    top_k: int = 5


def precision_at_k(retrieved_doc_ids: list[str], relevant: set[str], k: int) -> float:
    top = retrieved_doc_ids[: max(0, k)]
    if not top:
        return 0.0
    hits = sum(1 for item in top if item in relevant)
    return hits / len(top)


def recall_at_k(retrieved_doc_ids: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 1.0
    top = set(retrieved_doc_ids[: max(0, k)])
    return len(top & relevant) / len(relevant)


def citation_validity_rate(valid_count: int, invalid_count: int) -> float:
    total = valid_count + invalid_count
    if total == 0:
        return 1.0
    return valid_count / total


def run_retrieval_eval(
    manager: IndexManager, index_id: str, cases: list[EvalCase]
) -> dict[str, Any]:
    """Run deterministic retrieval & historical-leakage evaluation over ``cases``."""
    results: list[dict[str, Any]] = []
    precisions: list[float] = []
    recalls: list[float] = []
    leakage_count = 0

    for case in cases:
        rf = (
            RetrievalFilter(cutoff_timestamp=case.cutoff_timestamp)
            if case.cutoff_timestamp
            else None
        )
        hits = manager.search(
            index_id, case.query, top_k=case.top_k, retrieval_filter=rf
        )
        doc_ids = [str(hit.metadata.get("document_id") or "") for hit in hits]
        unique_docs: list[str] = []
        for doc_id in doc_ids:
            if doc_id and doc_id not in unique_docs:
                unique_docs.append(doc_id)
        relevant = set(case.expected_doc_ids)
        forbidden = set(case.forbidden_doc_ids)
        leaked = sorted(set(unique_docs) & forbidden)
        if leaked:
            leakage_count += 1
        p = precision_at_k(unique_docs, relevant, case.top_k)
        r = recall_at_k(unique_docs, relevant, case.top_k)
        precisions.append(p)
        recalls.append(r)
        results.append(
            {
                "case_id": case.case_id,
                "precision_at_k": round(p, 4),
                "recall_at_k": round(r, 4),
                "leaked_doc_ids": leaked,
                "retrieved_doc_ids": unique_docs,
            }
        )

    n = len(cases) or 1
    return {
        "cases": len(cases),
        "mean_precision_at_k": round(sum(precisions) / n, 4),
        "mean_recall_at_k": round(sum(recalls) / n, 4),
        "temporal_leakage_cases": leakage_count,
        "results": results,
    }
