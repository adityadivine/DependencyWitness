"""Typed state schema for bounded, checkpointable agentic investigations."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class InvestigationState:
    investigation_id: str
    conversation_id: str
    question: str
    index_id: str
    query_kind: str = "simple"
    cutoff_timestamp: str | None = None
    selected_repositories: list[str] = field(default_factory=list)
    selected_packages: list[str] = field(default_factory=list)
    plan: list[str] = field(default_factory=list)
    completed_steps: list[str] = field(default_factory=list)
    retrieved_evidence: list[dict[str, Any]] = field(default_factory=list)
    tool_results: list[dict[str, Any]] = field(default_factory=list)
    pending_action: dict[str, Any] | None = None
    evidence_sufficient: bool = False
    retry_count: int = 0
    max_iterations: int = 6
    tool_calls: int = 0
    max_tool_calls: int = 12
    answer: dict[str, Any] | None = None
    error: str | None = None
    status: str = "running"

    def to_dict(self) -> dict[str, Any]:
        return {
            "investigation_id": self.investigation_id,
            "conversation_id": self.conversation_id,
            "question": self.question,
            "index_id": self.index_id,
            "query_kind": self.query_kind,
            "cutoff_timestamp": self.cutoff_timestamp,
            "selected_repositories": list(self.selected_repositories),
            "selected_packages": list(self.selected_packages),
            "plan": list(self.plan),
            "completed_steps": list(self.completed_steps),
            "retrieved_evidence": list(self.retrieved_evidence),
            "tool_results": list(self.tool_results),
            "pending_action": self.pending_action,
            "evidence_sufficient": self.evidence_sufficient,
            "retry_count": self.retry_count,
            "max_iterations": self.max_iterations,
            "tool_calls": self.tool_calls,
            "max_tool_calls": self.max_tool_calls,
            "answer": self.answer,
            "error": self.error,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InvestigationState:
        return cls(
            investigation_id=str(data["investigation_id"]),
            conversation_id=str(data["conversation_id"]),
            question=str(data["question"]),
            index_id=str(data["index_id"]),
            query_kind=str(data.get("query_kind", "simple")),
            cutoff_timestamp=data.get("cutoff_timestamp"),
            selected_repositories=list(data.get("selected_repositories") or []),
            selected_packages=list(data.get("selected_packages") or []),
            plan=list(data.get("plan") or []),
            completed_steps=list(data.get("completed_steps") or []),
            retrieved_evidence=list(data.get("retrieved_evidence") or []),
            tool_results=list(data.get("tool_results") or []),
            pending_action=data.get("pending_action"),
            evidence_sufficient=bool(data.get("evidence_sufficient", False)),
            retry_count=int(data.get("retry_count", 0)),
            max_iterations=int(data.get("max_iterations", 6)),
            tool_calls=int(data.get("tool_calls", 0)),
            max_tool_calls=int(data.get("max_tool_calls", 12)),
            answer=data.get("answer"),
            error=data.get("error"),
            status=str(data.get("status", "running")),
        )
