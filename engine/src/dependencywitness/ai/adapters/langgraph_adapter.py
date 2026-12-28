"""Optional LangGraph StateGraph adapter (lazy import; requires ``uv sync --extra ai``)."""
from __future__ import annotations

from typing import Any, TypedDict

from dependencywitness.ai.agents.graph import classify_query, plan_steps
from dependencywitness.ai.agents.tools.evidence_tools import (
    deserialize_hit,
    search_evidence_tool,
    serialize_hit,
)
from dependencywitness.ai.chains.question_answering import build_rag_answer
from dependencywitness.ai.exceptions import OptionalDependencyError
from dependencywitness.ai.indexing.index_manager import IndexManager
from dependencywitness.ai.models.provider import LLMProvider


class _GraphState(TypedDict, total=False):
    question: str
    index_id: str
    cutoff_timestamp: str | None
    query_kind: str
    plan: list[str]
    completed_steps: list[str]
    evidence: list[dict[str, Any]]
    retry_count: int
    max_retries: int
    answer: dict[str, Any]


def build_langgraph_workflow(
    manager: IndexManager,
    provider: LLMProvider,
    model: str,
    *,
    top_k: int = 8,
) -> Any:
    """Compile a real ``langgraph.graph.StateGraph`` for read-only investigations."""
    try:
        from langgraph.graph import END, START, StateGraph
    except ImportError as exc:
        raise OptionalDependencyError(
            "langgraph is not installed. Run: uv sync --extra ai"
        ) from exc

    def classify_node(state: _GraphState) -> _GraphState:
        kind = classify_query(state["question"])
        steps = [*state.get("completed_steps", []), "classify_query"]
        return {"query_kind": kind, "completed_steps": steps}

    def plan_node(state: _GraphState) -> _GraphState:
        steps = [*state.get("completed_steps", []), "plan_investigation"]
        return {"plan": plan_steps(state.get("query_kind", "simple")), "completed_steps": steps}

    def retrieve_node(state: _GraphState) -> _GraphState:
        hits = search_evidence_tool(
            manager,
            state["index_id"],
            state["question"],
            top_k=top_k,
            cutoff_timestamp=state.get("cutoff_timestamp"),
        )
        seen = {item["chunk_id"] for item in state.get("evidence", [])}
        merged = list(state.get("evidence", []))
        for hit in hits:
            if hit.chunk_id not in seen:
                seen.add(hit.chunk_id)
                merged.append(serialize_hit(hit))
        steps = [*state.get("completed_steps", []), "retrieve_evidence"]
        return {
            "evidence": merged,
            "completed_steps": steps,
            "retry_count": state.get("retry_count", 0) + 1,
        }

    def route_after_retrieve(state: _GraphState) -> str:
        if state.get("evidence"):
            return "generate"
        if state.get("retry_count", 0) < state.get("max_retries", 2):
            return "retry"
        return "generate"

    def generate_node(state: _GraphState) -> _GraphState:
        hits = [deserialize_hit(item) for item in state.get("evidence", [])]
        grounded = build_rag_answer(state["question"], hits, provider, model)
        steps = [*state.get("completed_steps", []), "generate_answer"]
        return {"answer": grounded.to_dict(), "completed_steps": steps}

    graph = StateGraph(_GraphState)
    graph.add_node("classify", classify_node)
    graph.add_node("plan", plan_node)
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("generate", generate_node)
    graph.add_edge(START, "classify")
    graph.add_edge("classify", "plan")
    graph.add_edge("plan", "retrieve")
    graph.add_conditional_edges(
        "retrieve",
        route_after_retrieve,
        {"retry": "retrieve", "generate": "generate"},
    )
    graph.add_edge("generate", END)
    return graph.compile()
