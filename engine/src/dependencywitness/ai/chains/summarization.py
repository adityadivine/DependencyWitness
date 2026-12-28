"""Cross-repository, historical, failure-analysis and migration guidance helpers."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from dependencywitness.ai.chains.question_answering import (
    GroundedAnswer,
    build_rag_answer,
)
from dependencywitness.ai.indexing.index_manager import IndexManager
from dependencywitness.ai.models.provider import LLMProvider
from dependencywitness.ai.prompts.system import SYSTEM_PROMPT
from dependencywitness.ai.retrieval.filters import RetrievalFilter
from dependencywitness.ai.retrieval.hybrid import RetrievalHit

FAILURE_ASSISTANT_SYSTEM = (
    SYSTEM_PROMPT
    + "\nADDITIONAL RULE: Never claim a suggested failure explanation is a verified "
    "root cause unless the provided baseline and candidate experiment evidence proves it."
)

MIGRATION_ASSISTANT_SYSTEM = (
    SYSTEM_PROMPT
    + "\nADDITIONAL RULE: Clearly distinguish documented/observed migration evidence "
    "from AI-generated suggestions. Never claim to have modified any repository."
)


@dataclass(frozen=True)
class CrossRepoSummary:
    query: str
    cutoff_timestamp: str | None
    repositories_searched: list[str]
    hits_by_repository: dict[str, list[RetrievalHit]] = field(default_factory=dict)
    limitations: list[str] = field(default_factory=list)


def cross_repository_search(
    manager: IndexManager,
    index_id: str,
    query: str,
    *,
    repositories: list[str] | None = None,
    cutoff_timestamp: str | None = None,
    top_k: int = 8,
    max_candidates: int = 30,
) -> CrossRepoSummary:
    """Search across selected repositories while enforcing historical cutoffs."""
    grouped: dict[str, list[RetrievalHit]] = {}
    targets = repositories if repositories else [None]
    for repo_id in targets:
        rf = RetrievalFilter(
            repository_id=repo_id,
            cutoff_timestamp=cutoff_timestamp,
        )
        hits = manager.search(
            index_id,
            query,
            top_k=top_k,
            max_candidates=max_candidates,
            retrieval_filter=rf,
        )
        for hit in hits:
            key = str(hit.metadata.get("repository_id") or repo_id or "unspecified")
            grouped.setdefault(key, []).append(hit)
    limitations = [
        "Findings apply only to the analyzed repositories and indexed evidence."
    ]
    if cutoff_timestamp:
        limitations.append(
            f"Historical filter enforced: evidence after {cutoff_timestamp} excluded."
        )
    return CrossRepoSummary(
        query=query,
        cutoff_timestamp=cutoff_timestamp,
        repositories_searched=sorted(grouped.keys()),
        hits_by_repository=grouped,
        limitations=limitations,
    )


def analyze_compatibility_failure(
    question: str,
    hits: list[RetrievalHit],
    provider: LLMProvider,
    model: str,
) -> GroundedAnswer:
    """Investigate recorded baseline/candidate failures without fabricating root cause."""
    result = build_rag_answer(
        question,
        hits,
        provider,
        model,
        system_prompt=FAILURE_ASSISTANT_SYSTEM,
    )
    extra = "Suggested explanations are hypotheses unless confirmed by controlled experiments."
    limitations = list(dict.fromkeys([*result.limitations, extra]))
    return GroundedAnswer(
        question=result.question,
        answer=result.answer,
        citations=result.citations,
        invalid_citations=result.invalid_citations,
        limitations=limitations,
        evidence_sufficient=result.evidence_sufficient,
        model=result.model,
        epistemic_label="hypothesis",
    )


def build_migration_guidance(
    question: str,
    hits: list[RetrievalHit],
    provider: LLMProvider,
    model: str,
) -> dict[str, Any]:
    """Return structured migration guidance separating observed evidence from suggestions."""
    answer = build_rag_answer(
        question,
        hits,
        provider,
        model,
        system_prompt=MIGRATION_ASSISTANT_SYSTEM,
    )
    return {
        "observed_evidence": [c.to_dict() for c in answer.citations],
        "ai_suggestions": answer.answer,
        "evidence_sufficient": answer.evidence_sufficient,
        "limitations": answer.limitations,
        "epistemic_label": "ai_suggestion",
        "modifies_repository": False,
    }
