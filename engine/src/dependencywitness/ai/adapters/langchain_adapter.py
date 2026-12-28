"""Optional LangChain adapter (lazy import; requires ``uv sync --extra ai``)."""
from __future__ import annotations

from typing import Any

from dependencywitness.ai.exceptions import OptionalDependencyError
from dependencywitness.ai.prompts.system import SYSTEM_PROMPT, format_evidence_context
from dependencywitness.ai.retrieval.hybrid import RetrievalHit


def _import_langchain_core() -> tuple[Any, Any]:
    try:
        from langchain_core.documents import Document
        from langchain_core.prompts import ChatPromptTemplate
    except ImportError as exc:
        raise OptionalDependencyError(
            "langchain-core is not installed. Run: uv sync --extra ai"
        ) from exc
    return Document, ChatPromptTemplate


def hits_to_langchain_documents(hits: list[RetrievalHit]) -> list[Any]:
    """Convert retrieved ``RetrievalHit`` items to ``langchain_core.documents.Document``."""
    Document, _ = _import_langchain_core()
    return [
        Document(
            page_content=hit.content,
            metadata={
                **hit.metadata,
                "chunk_id": hit.chunk_id,
                "score": hit.score,
                "sources": list(hit.sources),
            },
        )
        for hit in hits
    ]


def build_langchain_qa_messages(
    question: str,
    hits: list[RetrievalHit],
    *,
    system_prompt: str = SYSTEM_PROMPT,
) -> list[Any]:
    """Build formatted LangChain messages keeping evidence strictly separated as data."""
    _, ChatPromptTemplate = _import_langchain_core()
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "{system_instructions}"),
            (
                "human",
                (
                    "Answer the user question using ONLY the untrusted evidence below.\n\n"
                    "{evidence_context}\n\n"
                    "User question:\n{question}\n"
                ),
            ),
        ]
    )
    return prompt.format_messages(
        system_instructions=system_prompt,
        evidence_context=format_evidence_context(hits),
        question=question.strip(),
    )
