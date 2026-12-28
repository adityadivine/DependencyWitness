import sys
import types
from pathlib import Path

import pytest

from dependencywitness.ai.adapters.langchain_adapter import (
    build_langchain_qa_messages,
    hits_to_langchain_documents,
)
from dependencywitness.ai.adapters.langgraph_adapter import build_langgraph_workflow
from dependencywitness.ai.exceptions import OptionalDependencyError
from dependencywitness.ai.indexing.index_manager import IndexManager
from dependencywitness.ai.models.embeddings import LocalHashEmbeddings
from dependencywitness.ai.retrieval.hybrid import RetrievalHit


def test_adapters_fail_cleanly_without_optional_dependencies(tmp_path: Path, monkeypatch):
    monkeypatch.setitem(sys.modules, "langchain_core", None)
    monkeypatch.setitem(sys.modules, "langchain_core.documents", None)
    monkeypatch.setitem(sys.modules, "langchain_core.prompts", None)
    with pytest.raises(OptionalDependencyError, match="uv sync --extra ai"):
        hits_to_langchain_documents([])

    monkeypatch.setitem(sys.modules, "langgraph", None)
    monkeypatch.setitem(sys.modules, "langgraph.graph", None)
    manager = IndexManager(tmp_path / "lg", LocalHashEmbeddings())

    class _DummyProvider:
        name = "dummy"

        def is_available(self):
            return False

        def list_models(self):
            return []

        def generate(self, req):
            raise AssertionError("not called")

    with pytest.raises(OptionalDependencyError, match="uv sync --extra ai"):
        build_langgraph_workflow(manager, _DummyProvider(), "mock")


def test_langchain_adapter_converts_documents_and_preserves_evidence_framing(monkeypatch):
    class _FakeDoc:
        def __init__(self, page_content, metadata):
            self.page_content = page_content
            self.metadata = metadata

    class _FakePrompt:
        def __init__(self, messages):
            self.messages = messages

        @classmethod
        def from_messages(cls, messages):
            return cls(messages)

        def format_messages(self, **kwargs):
            return [
                (role, template.format(**kwargs)) for role, template in self.messages
            ]

    lc_mod = types.ModuleType("langchain_core")
    doc_mod = types.ModuleType("langchain_core.documents")
    doc_mod.Document = _FakeDoc  # type: ignore[attr-defined]
    prompt_mod = types.ModuleType("langchain_core.prompts")
    prompt_mod.ChatPromptTemplate = _FakePrompt  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "langchain_core", lc_mod)
    monkeypatch.setitem(sys.modules, "langchain_core.documents", doc_mod)
    monkeypatch.setitem(sys.modules, "langchain_core.prompts", prompt_mod)

    hit = RetrievalHit(
        chunk_id="c1",
        score=0.5,
        content="Router change note",
        metadata={"source_type": "documentation", "evidence_id": "ev-1"},
        sources=("keyword",),
    )
    docs = hits_to_langchain_documents([hit])
    assert len(docs) == 1
    assert docs[0].metadata["chunk_id"] == "c1"
    msgs = build_langchain_qa_messages("What changed?", [hit])
    assert msgs[0][0] == "system"
    assert 'untrusted="true"' in msgs[1][1]
