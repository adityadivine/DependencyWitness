import json
from pathlib import Path

from dependencywitness.ai.chains.summarization import (
    analyze_compatibility_failure,
    build_migration_guidance,
    cross_repository_search,
)
from dependencywitness.ai.indexing.index_manager import IndexManager
from dependencywitness.ai.ingestion.documents import make_document
from dependencywitness.ai.models.embeddings import LocalHashEmbeddings
from dependencywitness.ai.models.provider import GenerationRequest, GenerationResponse
from dependencywitness.ai.retrieval.hybrid import RetrievalHit


class _MockProvider:
    name = "mock"

    def __init__(self, reply: str) -> None:
        self.reply = reply

    def is_available(self) -> bool:
        return True

    def list_models(self):
        return []

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        return GenerationResponse(model=request.model, text=self.reply)


def test_cross_repository_search_respects_historical_cutoff(tmp_path: Path):
    manager = IndexManager(tmp_path / "ai-store", LocalHashEmbeddings())
    docs = [
        make_document(
            document_id="d1",
            content="repo-a adopted express 5 router",
            source_type="manifest",
            investigation_id="inv-1",
            repository_id="org/repo-a",
            source_timestamp="2022-05-01T00:00:00Z",
        ),
        make_document(
            document_id="d2",
            content="repo-b adopted express 5 router later",
            source_type="manifest",
            investigation_id="inv-1",
            repository_id="org/repo-b",
            source_timestamp="2024-08-01T00:00:00Z",
        ),
    ]
    manager.index_documents("idx-1", "inv-1", [d for d in docs if d is not None])
    summary = cross_repository_search(
        manager,
        "idx-1",
        "express router",
        repositories=["org/repo-a", "org/repo-b"],
        cutoff_timestamp="2022-12-31T23:59:59Z",
    )
    assert "org/repo-a" in summary.hits_by_repository
    assert "org/repo-b" not in summary.hits_by_repository
    assert any("2022-12-31" in item for item in summary.limitations)


def test_failure_assistant_and_migration_guidance_label_epistemic_status():
    hits = [
        RetrievalHit(
            chunk_id="c1",
            score=0.5,
            content="Candidate build failed with exit code 2",
            metadata={"source_type": "experiment", "evidence_id": "ev-1"},
            sources=("keyword",),
        )
    ]
    provider = _MockProvider(
        json.dumps(
            {
                "answer": "Check breaking API changes.",
                "citations": ["c1"],
                "limitations": [],
                "evidence_sufficient": True,
            }
        )
    )
    failure = analyze_compatibility_failure("Why did it fail?", hits, provider, "mock")
    assert failure.epistemic_label == "hypothesis"
    assert any("hypotheses" in item for item in failure.limitations)

    guidance = build_migration_guidance("How to migrate?", hits, provider, "mock")
    assert guidance["epistemic_label"] == "ai_suggestion"
    assert guidance["modifies_repository"] is False
    assert len(guidance["observed_evidence"]) == 1
