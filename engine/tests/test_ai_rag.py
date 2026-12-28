import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from dependencywitness.ai.exceptions import AIError
from dependencywitness.ai.indexing.chunking import chunk_document
from dependencywitness.ai.indexing.index_manager import IndexManager
from dependencywitness.ai.indexing.keyword_store import KeywordStore, sanitize_fts_query
from dependencywitness.ai.ingestion.documents import (
    ingest_investigation,
    make_document,
    normalize_text,
)
from dependencywitness.ai.models.embeddings import LocalHashEmbeddings
from dependencywitness.ai.retrieval.filters import RetrievalFilter
from dependencywitness.ai.retrieval.hybrid import reciprocal_rank_fusion
from dependencywitness.cli import app

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "packages/contracts/fixtures/valid-experiment.json"
)


class _CountingEmbedder(LocalHashEmbeddings):
    def __init__(self) -> None:
        super().__init__(dimension=32)
        self.calls = 0
        self.texts_embedded = 0

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        self.texts_embedded += len(texts)
        return super().embed(texts)


def test_normalize_rejects_binary_and_redacts_secrets():
    with pytest.raises(AIError, match="Binary"):
        normalize_text("hello\x00world")
    cleaned = normalize_text("token=supersecret123\r\n\r\n\r\nline2   ")
    assert "supersecret123" not in cleaned
    assert "[REDACTED]" in cleaned
    assert "\r" not in cleaned
    assert "\n\n\n" not in cleaned


def test_content_aware_chunking_preserves_metadata_and_line_ranges():
    doc = make_document(
        document_id="doc-1",
        content="# Intro\nhello\n\n## Migration\nupdate express to v5",
        source_type="documentation",
        investigation_id="inv-1",
        repository_id="org/app",
        source_timestamp="2024-01-10T00:00:00Z",
    )
    assert doc is not None
    chunks = chunk_document(doc, max_chars=200)
    assert len(chunks) == 2
    assert chunks[0].line_start == 1
    assert chunks[1].content.startswith("## Migration")
    assert chunks[1].metadata["repository_id"] == "org/app"

    code_doc = make_document(
        document_id="code-1",
        content="export function first() {\n  return 1;\n}\nexport function second() {\n  return 2;\n}",
        source_type="source_code",
        investigation_id="inv-1",
    )
    assert code_doc is not None
    code_chunks = chunk_document(code_doc, max_chars=200)
    assert len(code_chunks) == 2


def test_keyword_store_sanitizes_queries_and_ranks_exact_identifiers(tmp_path: Path):
    assert sanitize_fts_query('foo "bar" OR (baz)*') != ""
    store = KeywordStore(tmp_path / "kw.sqlite")
    store.upsert(
        "idx-1",
        [
            ("c1", "TypeError: router.param is deprecated in Express 5", {"source_type": "finding"}),
            ("c2", "Readme installation notes for demo package", {"source_type": "documentation"}),
        ],
    )
    hits = store.search("idx-1", 'router.param "OR" (((unbalanced')
    assert len(hits) == 1
    assert hits[0].chunk_id == "c1"


def test_incremental_indexing_deduplicates_and_enforces_historical_cutoff(tmp_path: Path):
    embedder = _CountingEmbedder()
    manager = IndexManager(tmp_path / "ai-idx", embedder)
    old_doc = make_document(
        document_id="doc-2022",
        content="Express 4 router documentation from 2022.",
        source_type="documentation",
        investigation_id="inv-1",
        source_timestamp="2022-06-01T00:00:00Z",
    )
    new_doc = make_document(
        document_id="doc-2024",
        content="Express 5 router breaking change from 2024.",
        source_type="documentation",
        investigation_id="inv-1",
        source_timestamp="2024-06-01T00:00:00Z",
    )
    assert old_doc is not None and new_doc is not None
    first = manager.index_documents("idx-1", "inv-1", [old_doc, new_doc])
    assert first.chunks_embedded == 2
    assert first.chunks_skipped_duplicate == 0
    embedded_before = embedder.texts_embedded

    # Re-indexing identical content skips embedding completely.
    second = manager.index_documents("idx-1", "inv-1", [old_doc, new_doc])
    assert second.chunks_embedded == 0
    assert second.chunks_skipped_duplicate == 2
    assert embedder.texts_embedded == embedded_before

    # Historical cutoff strictly excludes 2024 evidence.
    historical_hits = manager.search(
        "idx-1",
        "Express router",
        retrieval_filter=RetrievalFilter(cutoff_timestamp="2022-12-31T23:59:59Z"),
    )
    assert [hit.chunk_id for hit in historical_hits]
    assert all("doc-2024" not in hit.chunk_id for hit in historical_hits)
    assert any("doc-2022" in hit.chunk_id for hit in historical_hits)


def test_rrf_fuses_semantic_and_keyword_and_respects_filter():
    sem = [
        ("a", "text a", {"source_timestamp": "2024-01-01T00:00:00Z"}),
        ("b", "text b", {"source_timestamp": "2022-01-01T00:00:00Z"}),
    ]
    kw = [
        ("b", "text b", {"source_timestamp": "2022-01-01T00:00:00Z"}),
        ("c", "text c", {"source_timestamp": "2022-02-01T00:00:00Z"}),
    ]
    hits = reciprocal_rank_fusion(
        sem,
        kw,
        top_k=5,
        retrieval_filter=RetrievalFilter(cutoff_timestamp="2022-12-31T00:00:00Z"),
    )
    assert [hit.chunk_id for hit in hits] == ["b", "c"]
    assert hits[0].sources == ("keyword", "semantic")


def test_cli_ai_index_and_search_end_to_end(tmp_path: Path):
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    docs = ingest_investigation(data)
    assert len(docs) >= 3
    runner = CliRunner()
    idx_dir = tmp_path / "ai-store"
    res = runner.invoke(
        app,
        [
            "ai", "index",
            "--artifact", str(FIXTURE),
            "--index-dir", str(idx_dir),
            "--use-hash-fallback",
        ],
    )
    assert res.exit_code == 0, res.output
    assert "embedded=" in res.stdout

    search = runner.invoke(
        app,
        [
            "ai", "search",
            "--index-id", data["id"],
            "--query", "verified_compatible",
            "--index-dir", str(idx_dir),
            "--use-hash-fallback",
        ],
    )
    assert search.exit_code == 0, search.output
    assert "finding" in search.stdout.lower() or "experiment" in search.stdout.lower()


def test_index_manager_rejects_model_or_dimension_mismatch(tmp_path: Path):
    from dependencywitness.ai.exceptions import IndexStorageError

    store_dir = tmp_path / "mismatch"
    m1 = IndexManager(store_dir, LocalHashEmbeddings(dimension=32))
    doc = make_document(
        document_id="d1",
        content="express 5 migration notes",
        source_type="documentation",
        investigation_id="inv-1",
    )
    assert doc is not None
    m1.index_documents("idx-mm", "inv-1", [doc])

    m2 = IndexManager(store_dir, LocalHashEmbeddings(dimension=64))
    with pytest.raises(IndexStorageError, match="model mismatch"):
        m2.search("idx-mm", "express")
    with pytest.raises(IndexStorageError, match="model mismatch"):
        m2.index_documents("idx-mm", "inv-1", [doc])
