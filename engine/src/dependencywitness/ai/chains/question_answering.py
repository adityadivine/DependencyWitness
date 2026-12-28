"""Grounded RAG question answering with strict citation validation."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from dependencywitness.ai.models.provider import GenerationRequest, LLMProvider
from dependencywitness.ai.prompts.system import SYSTEM_PROMPT, build_qa_prompt
from dependencywitness.ai.retrieval.hybrid import RetrievalHit


@dataclass(frozen=True)
class Citation:
    chunk_id: str
    evidence_id: str | None = None
    repository_id: str | None = None
    commit_sha: str | None = None
    file_path: str | None = None
    line_start: int | None = None
    line_end: int | None = None
    package_version: str | None = None
    source_url: str | None = None
    excerpt: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "evidence_id": self.evidence_id,
            "repository_id": self.repository_id,
            "commit_sha": self.commit_sha,
            "file_path": self.file_path,
            "line_start": self.line_start,
            "line_end": self.line_end,
            "package_version": self.package_version,
            "source_url": self.source_url,
            "excerpt": self.excerpt,
        }


@dataclass(frozen=True)
class GroundedAnswer:
    question: str
    answer: str
    citations: list[Citation] = field(default_factory=list)
    invalid_citations: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    evidence_sufficient: bool = False
    model: str = ""
    epistemic_label: str = "ai_interpretation"

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "answer": self.answer,
            "citations": [item.to_dict() for item in self.citations],
            "invalid_citations": list(self.invalid_citations),
            "limitations": list(self.limitations),
            "evidence_sufficient": self.evidence_sufficient,
            "model": self.model,
            "epistemic_label": self.epistemic_label,
        }


def validate_citations(
    raw_ids: list[str], hits: list[RetrievalHit]
) -> tuple[list[Citation], list[str]]:
    """Verify every cited chunk/evidence ID exists in ``hits``."""
    by_chunk: dict[str, RetrievalHit] = {hit.chunk_id: hit for hit in hits}
    by_evidence: dict[str, RetrievalHit] = {}
    for hit in hits:
        ev_id = hit.metadata.get("evidence_id")
        if isinstance(ev_id, str) and ev_id:
            by_evidence.setdefault(ev_id, hit)

    valid: list[Citation] = []
    invalid: list[str] = []
    seen_chunks: set[str] = set()
    for raw in raw_ids:
        if not isinstance(raw, str) or not raw.strip():
            continue
        key = raw.strip()
        hit = by_chunk.get(key) or by_evidence.get(key)
        if hit is None:
            invalid.append(key)
            continue
        if hit.chunk_id in seen_chunks:
            continue
        seen_chunks.add(hit.chunk_id)
        meta = hit.metadata
        valid.append(
            Citation(
                chunk_id=hit.chunk_id,
                evidence_id=meta.get("evidence_id"),
                repository_id=meta.get("repository_id"),
                commit_sha=meta.get("commit_sha"),
                file_path=meta.get("file_path"),
                line_start=meta.get("line_start"),
                line_end=meta.get("line_end"),
                package_version=meta.get("package_version"),
                source_url=meta.get("source_url"),
                excerpt=hit.content[:300],
            )
        )
    return valid, invalid


def _parse_structured_output(text: str) -> tuple[str, list[str], list[str], bool]:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if len(lines) >= 3 and lines[-1].strip().startswith("```"):
            stripped = "\n".join(lines[1:-1]).strip()
    try:
        parsed = json.loads(stripped)
    except ValueError:
        return (
            text.strip(),
            [],
            ["Model returned unstructured text; citations could not be automatically verified."],
            False,
        )
    if not isinstance(parsed, dict) or not isinstance(parsed.get("answer"), str):
        return (
            text.strip(),
            [],
            ["Model returned unexpected JSON shape; citations could not be verified."],
            False,
        )
    raw_citations = parsed.get("citations")
    citations = (
        [str(item) for item in raw_citations if isinstance(item, str)]
        if isinstance(raw_citations, list)
        else []
    )
    raw_limitations = parsed.get("limitations")
    limitations = (
        [str(item) for item in raw_limitations if isinstance(item, str)]
        if isinstance(raw_limitations, list)
        else []
    )
    sufficient = bool(parsed.get("evidence_sufficient", False))
    return parsed["answer"].strip(), citations, limitations, sufficient


def build_rag_answer(
    question: str,
    hits: list[RetrievalHit],
    provider: LLMProvider,
    model: str,
    *,
    system_prompt: str = SYSTEM_PROMPT,
    max_tokens: int = 1024,
) -> GroundedAnswer:
    """Generate a grounded answer from retrieved evidence and validate citations."""
    if not hits:
        return GroundedAnswer(
            question=question,
            answer="Insufficient indexed evidence to answer this question.",
            citations=[],
            invalid_citations=[],
            limitations=["No matching indexed evidence was retrieved."],
            evidence_sufficient=False,
            model=model,
        )
    prompt = build_qa_prompt(question, hits)
    response = provider.generate(
        GenerationRequest(
            model=model,
            prompt=prompt,
            system=system_prompt,
            temperature=0.0,
            max_tokens=max_tokens,
        )
    )
    answer_text, raw_citations, limitations, sufficient = _parse_structured_output(
        response.text
    )
    valid_citations, invalid_citations = validate_citations(raw_citations, hits)
    if invalid_citations:
        limitations.append(
            f"Removed {len(invalid_citations)} unverified citation(s) not present in retrieved evidence."
        )
    if not valid_citations:
        sufficient = False
        if "No validated citations" not in " ".join(limitations):
            limitations.append(
                "No validated citations linked to this answer; treat as unverified interpretation."
            )
    limitations.append(
        "AI-generated interpretation; only the deterministic engine assigns verified compatibility classifications."
    )
    return GroundedAnswer(
        question=question,
        answer=answer_text,
        citations=valid_citations,
        invalid_citations=invalid_citations,
        limitations=list(dict.fromkeys(limitations)),
        evidence_sufficient=sufficient,
        model=response.model,
    )
