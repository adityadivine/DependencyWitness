"""Bounded, checkpointable agentic investigation workflow (LangGraph-compatible)."""
from __future__ import annotations

import re
import threading
from collections.abc import Callable
from typing import Any
from uuid import uuid4

from dependencywitness.ai.agents.state import InvestigationState
from dependencywitness.ai.agents.tools.domain_tools import (
    evaluate_package_semver_tool,
    search_compatibility_tool,
    search_git_history_tool,
    search_github_evidence_tool,
)
from dependencywitness.ai.agents.tools.evidence_tools import (
    deserialize_hit,
    search_evidence_tool,
    serialize_hit,
)
from dependencywitness.ai.chains.question_answering import build_rag_answer
from dependencywitness.ai.indexing.index_manager import IndexManager
from dependencywitness.ai.models.provider import LLMProvider
from dependencywitness.ai.storage.checkpoints import CheckpointStore

_COMPLEX_MARKERS = (
    "compare",
    "across",
    "migration",
    "pattern",
    "history",
    "why",
    "inconclusive",
    "failure",
    "breaking",
    "timeline",
    "first",
)


_RANGE_PATTERN = re.compile(r"(?:^|\s)([\^~><=]=?\d+\.\d+\.\d+)(?=\s|$|[,;?.)])")
_VERSION_PATTERN = re.compile(r"(?:^|\s)(v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)(?=\s|$|[,;?.)])")


def _extract_semver_pair(question: str) -> tuple[str, str] | None:
    range_match = _RANGE_PATTERN.search(question)
    if not range_match:
        return None
    version_match = _VERSION_PATTERN.search(question)
    if not version_match:
        return None
    return (version_match.group(1), range_match.group(1))


def classify_query(question: str) -> str:
    """Deterministic routing heuristic avoiding unnecessary LLM calls."""
    lowered = question.lower()
    if len(question.split()) >= 10 or any(word in lowered for word in _COMPLEX_MARKERS):
        return "complex"
    return "simple"


def plan_steps(query_kind: str) -> list[str]:
    if query_kind == "simple":
        return ["retrieve_evidence", "evaluate_evidence", "generate_answer"]
    return [
        "retrieve_findings",
        "retrieve_experiments",
        "retrieve_manifests",
        "evaluate_evidence",
        "generate_answer",
    ]


def _merge_evidence(
    existing: list[dict[str, Any]], new_items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    seen = {item["chunk_id"] for item in existing}
    merged = list(existing)
    for item in new_items:
        if item["chunk_id"] not in seen:
            seen.add(item["chunk_id"])
            merged.append(item)
    return merged


def run_investigation(
    *,
    question: str,
    index_id: str,
    manager: IndexManager,
    provider: LLMProvider,
    model: str,
    checkpoint_store: CheckpointStore | None = None,
    state: InvestigationState | None = None,
    cutoff_timestamp: str | None = None,
    max_iterations: int = 6,
    max_tool_calls: int = 12,
    top_k: int = 8,
    require_approval: bool = False,
    approved: bool = False,
    cancel_event: threading.Event | None = None,
    on_event: Callable[[str, dict[str, Any]], None] | None = None,
) -> InvestigationState:
    """Execute or resume a bounded, read-only multi-step investigation."""

    def emit(event: str, payload: dict[str, Any]) -> None:
        if on_event is not None:
            on_event(event, payload)

    def checkpoint(current: InvestigationState) -> None:
        if checkpoint_store is not None:
            checkpoint_store.save(current)

    if state is None:
        state = InvestigationState(
            investigation_id=f"ai-inv-{uuid4().hex[:12]}",
            conversation_id=f"conv-{uuid4().hex[:12]}",
            question=question,
            index_id=index_id,
            cutoff_timestamp=cutoff_timestamp,
            max_iterations=max_iterations,
            max_tool_calls=max_tool_calls,
        )
    state.status = "running"
    state.error = None
    emit("investigation_started", {"investigation_id": state.investigation_id})

    def cancelled() -> bool:
        if cancel_event is not None and cancel_event.is_set():
            state.status = "cancelled"
            checkpoint(state)
            emit("investigation_cancelled", {"investigation_id": state.investigation_id})
            return True
        return False

    try:
        if "classify_query" not in state.completed_steps:
            if cancelled():
                return state
            state.query_kind = classify_query(state.question)
            state.completed_steps.append("classify_query")
            checkpoint(state)

        if "plan_investigation" not in state.completed_steps:
            if cancelled():
                return state
            state.plan = plan_steps(state.query_kind)
            state.completed_steps.append("plan_investigation")
            checkpoint(state)

        # Read-only retrieval steps using narrowly scoped domain tools.
        if state.query_kind == "simple":
            retrieval_plan: list[tuple[str, str, Callable[[], list[Any]]]] = [
                (
                    "retrieve_evidence",
                    "search_evidence_tool",
                    lambda: search_evidence_tool(
                        manager,
                        state.index_id,
                        state.question,
                        top_k=top_k,
                        cutoff_timestamp=state.cutoff_timestamp,
                    ),
                )
            ]
        else:
            retrieval_plan = [
                (
                    "retrieve_findings",
                    "search_compatibility_tool",
                    lambda: search_compatibility_tool(
                        manager,
                        state.index_id,
                        state.question,
                        top_k=top_k,
                        cutoff_timestamp=state.cutoff_timestamp,
                    ),
                ),
                (
                    "retrieve_experiments",
                    "search_git_history_tool",
                    lambda: search_git_history_tool(
                        manager,
                        state.index_id,
                        state.question,
                        top_k=top_k,
                        cutoff_timestamp=state.cutoff_timestamp,
                    ),
                ),
                (
                    "retrieve_manifests",
                    "search_github_evidence_tool",
                    lambda: search_github_evidence_tool(
                        manager,
                        state.index_id,
                        state.question,
                        top_k=top_k,
                        cutoff_timestamp=state.cutoff_timestamp,
                    ),
                ),
            ]
        for step_name, tool_name, runner in retrieval_plan:
            if step_name in state.completed_steps:
                continue
            if cancelled():
                return state
            if state.tool_calls >= state.max_tool_calls:
                break
            emit("tool_started", {"step": step_name, "tool": tool_name})
            hits = runner()
            state.tool_calls += 1
            state.retrieved_evidence = _merge_evidence(
                state.retrieved_evidence, [serialize_hit(hit) for hit in hits]
            )
            state.tool_results.append(
                {
                    "step": step_name,
                    "tool": tool_name,
                    "hits": len(hits),
                }
            )
            state.completed_steps.append(step_name)
            checkpoint(state)
            emit("tool_completed", {"step": step_name, "tool": tool_name, "hits": len(hits)})

        # Optional deterministic semver range check when question includes both version and range.
        semver_pair = _extract_semver_pair(state.question)
        if (
            semver_pair is not None
            and "evaluate_semver" not in state.completed_steps
            and state.tool_calls < state.max_tool_calls
            and not cancelled()
        ):
            version, range_spec = semver_pair
            emit(
                "tool_started",
                {"step": "evaluate_semver", "tool": "evaluate_package_semver_tool"},
            )
            semver_result = evaluate_package_semver_tool(version, range_spec)
            state.tool_calls += 1
            state.tool_results.append(
                {
                    "step": "evaluate_semver",
                    "tool": "evaluate_package_semver_tool",
                    "result": semver_result,
                }
            )
            state.completed_steps.append("evaluate_semver")
            checkpoint(state)
            emit(
                "tool_completed",
                {
                    "step": "evaluate_semver",
                    "tool": "evaluate_package_semver_tool",
                    "satisfies": semver_result["satisfies"],
                },
            )

        # Bounded evaluation & retry loop.
        while (
            len(state.retrieved_evidence) < 2
            and state.retry_count < state.max_iterations
            and state.tool_calls < state.max_tool_calls
        ):
            if cancelled():
                return state
            state.retry_count += 1
            broad_hits = search_evidence_tool(
                manager,
                state.index_id,
                state.question,
                top_k=top_k,
                cutoff_timestamp=state.cutoff_timestamp,
            )
            state.tool_calls += 1
            before = len(state.retrieved_evidence)
            state.retrieved_evidence = _merge_evidence(
                state.retrieved_evidence, [serialize_hit(hit) for hit in broad_hits]
            )
            checkpoint(state)
            if len(state.retrieved_evidence) == before:
                break

        state.evidence_sufficient = bool(state.retrieved_evidence)
        if "evaluate_evidence" not in state.completed_steps:
            state.completed_steps.append("evaluate_evidence")
            checkpoint(state)
        emit(
            "evidence_evaluated",
            {
                "count": len(state.retrieved_evidence),
                "sufficient": state.evidence_sufficient,
            },
        )

        # Optional human approval gate before answer generation.
        if require_approval and not approved:
            state.status = "awaiting_approval"
            state.pending_action = {
                "action": "generate_answer",
                "model": model,
                "evidence_count": len(state.retrieved_evidence),
            }
            checkpoint(state)
            emit("approval_required", dict(state.pending_action))
            return state

        state.pending_action = None
        if cancelled():
            return state
        hits = [deserialize_hit(item) for item in state.retrieved_evidence]
        grounded = build_rag_answer(state.question, hits, provider, model)
        state.answer = grounded.to_dict()
        state.completed_steps.append("generate_answer")
        state.status = "completed"
        checkpoint(state)
        emit("investigation_completed", {"investigation_id": state.investigation_id})
        return state
    except Exception as exc:  # noqa: BLE001 - persist safe failure state
        state.status = "failed"
        state.error = type(exc).__name__
        checkpoint(state)
        emit("investigation_failed", {"error": state.error})
        return state
