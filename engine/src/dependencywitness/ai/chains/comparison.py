"""Comparison prompt builder for cross-repository and version-diff queries."""
from __future__ import annotations

from dependencywitness.ai.prompts.system import format_evidence_context
from dependencywitness.ai.retrieval.hybrid import RetrievalHit


def build_comparison_prompt(
    question: str,
    hits: list[RetrievalHit],
    *,
    targets: list[str] | None = None,
) -> str:
    """Build a structured comparison prompt scoped strictly to analyzed evidence."""
    scope = ", ".join(targets) if targets else "the indexed repositories/versions"
    return (
        f"Compare {scope} using ONLY the untrusted evidence below. "
        "Do not generalize beyond the analyzed repositories or versions.\n\n"
        f"{format_evidence_context(hits)}\n\n"
        f"Comparison question:\n{question.strip()}\n"
    )
