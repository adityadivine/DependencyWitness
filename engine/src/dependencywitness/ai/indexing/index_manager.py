"""Incremental local index manager orchestrating chunking, deduplication and hybrid search."""
from __future__ import annotations

import json
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dependencywitness.ai.exceptions import IndexStorageError
from dependencywitness.ai.indexing.chunking import chunk_document
from dependencywitness.ai.indexing.keyword_store import KeywordStore
from dependencywitness.ai.indexing.vector_store import LocalVectorStore
from dependencywitness.ai.ingestion.documents import EvidenceDocument
from dependencywitness.ai.models.embeddings import EmbeddingProvider
from dependencywitness.ai.retrieval.filters import RetrievalFilter
from dependencywitness.ai.retrieval.hybrid import RetrievalHit, reciprocal_rank_fusion
from dependencywitness.ai.storage.indexes import IndexMetadataStore


@dataclass(frozen=True)
class IndexingSummary:
    index_id: str
    documents_seen: int
    chunks_total: int
    chunks_embedded: int
    chunks_skipped_duplicate: int


class IndexManager:
    """Coordinate SQLite metadata, FTS5 keyword index and local vector store."""

    def __init__(self, index_dir: Path, embedder: EmbeddingProvider) -> None:
        self.index_dir = index_dir
        self.embedder = embedder
        self.db_path = index_dir / "metadata.sqlite"
        self.metadata = IndexMetadataStore(self.db_path)
        self.keywords = KeywordStore(self.db_path)

    def _vector_path(self, index_id: str) -> Path:
        safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in index_id)
        return self.index_dir / f"{safe}.vectors.json"

    def _existing_hashes(self, index_id: str) -> set[str]:
        import sqlite3

        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute(
                "SELECT content_hash FROM chunks WHERE index_id = ?", (index_id,)
            ).fetchall()
        return {str(row[0]) for row in rows}

    def _load_chunks_by_id(
        self, index_id: str, chunk_ids: list[str]
    ) -> dict[str, tuple[str, dict[str, Any]]]:
        import sqlite3

        if not chunk_ids:
            return {}
        placeholders = ",".join("?" for _ in chunk_ids)
        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute(
                f"SELECT chunk_id, content, metadata_json FROM chunks "
                f"WHERE index_id = ? AND chunk_id IN ({placeholders})",
                [index_id, *chunk_ids],
            ).fetchall()
        result: dict[str, tuple[str, dict[str, Any]]] = {}
        for chunk_id, content, metadata_json in rows:
            try:
                meta = json.loads(metadata_json)
            except ValueError:
                meta = {}
            result[str(chunk_id)] = (str(content), meta if isinstance(meta, dict) else {})
        return result

    def _verify_model_match(self, index_id: str) -> None:
        record = self.metadata.get_index(index_id)
        if record is None:
            raise IndexStorageError(f"Unknown index: {index_id}")
        if (
            record.embedding_model != self.embedder.model_name
            or record.dimension != self.embedder.dimension
        ):
            raise IndexStorageError(
                f"Index model mismatch for {index_id}: index uses "
                f"{record.embedding_model} ({record.dimension}d), embedder is "
                f"{self.embedder.model_name} ({self.embedder.dimension}d)."
            )

    def index_documents(
        self,
        index_id: str,
        investigation_id: str,
        documents: list[EvidenceDocument],
        *,
        max_chunks: int = 10_000,
    ) -> IndexingSummary:
        if self.metadata.get_index(index_id) is None:
            self.metadata.create_index(
                index_id,
                investigation_id,
                self.embedder.model_name,
                self.embedder.dimension,
            )
        else:
            self._verify_model_match(index_id)
        existing_hashes = self._existing_hashes(index_id)
        vec_path = self._vector_path(index_id)
        vectors = (
            LocalVectorStore.load(vec_path)
            if vec_path.exists()
            else LocalVectorStore(self.embedder.dimension)
        )

        new_chunks = []
        skipped = 0
        total_seen = 0
        for doc in documents:
            for chunk in chunk_document(doc):
                total_seen += 1
                if total_seen > max_chunks:
                    raise IndexStorageError(
                        f"Indexing exceeded max_chunks limit ({max_chunks})."
                    )
                if chunk.content_hash in existing_hashes:
                    skipped += 1
                    continue
                existing_hashes.add(chunk.content_hash)
                new_chunks.append(chunk)

        if new_chunks:
            embeddings = self.embedder.embed([chunk.content for chunk in new_chunks])
            vectors.add([chunk.chunk_id for chunk in new_chunks], embeddings)
            vectors.save(vec_path)
            self.metadata.upsert_chunks(
                index_id,
                [
                    (chunk.chunk_id, chunk.content_hash, chunk.content, chunk.metadata)
                    for chunk in new_chunks
                ],
            )
            self.keywords.upsert(
                index_id,
                [(chunk.chunk_id, chunk.content, chunk.metadata) for chunk in new_chunks],
            )

        record = self.metadata.get_index(index_id)
        return IndexingSummary(
            index_id=index_id,
            documents_seen=len(documents),
            chunks_total=record.chunk_count if record else 0,
            chunks_embedded=len(new_chunks),
            chunks_skipped_duplicate=skipped,
        )

    def search(
        self,
        index_id: str,
        query: str,
        *,
        top_k: int = 8,
        max_candidates: int = 30,
        retrieval_filter: RetrievalFilter | None = None,
    ) -> list[RetrievalHit]:
        self._verify_model_match(index_id)
        vec_path = self._vector_path(index_id)
        semantic_list: list[tuple[str, str, dict[str, Any]]] = []
        if vec_path.exists():
            vectors = LocalVectorStore.load(vec_path)
            q_vec = self.embedder.embed([query])[0]
            raw_vec_hits = vectors.search(q_vec, top_k=max_candidates)
            lookup = self._load_chunks_by_id(
                index_id, [hit.chunk_id for hit in raw_vec_hits]
            )
            for hit in raw_vec_hits:
                if hit.chunk_id in lookup:
                    content, meta = lookup[hit.chunk_id]
                    semantic_list.append((hit.chunk_id, content, meta))

        kw_hits = self.keywords.search(index_id, query, limit=max_candidates)
        keyword_list = [
            (hit.chunk_id, hit.content, hit.metadata) for hit in kw_hits
        ]
        return reciprocal_rank_fusion(
            semantic_list,
            keyword_list,
            top_k=top_k,
            retrieval_filter=retrieval_filter,
        )

    def delete_index(self, index_id: str) -> bool:
        vec_path = self._vector_path(index_id)
        if vec_path.exists():
            vec_path.unlink()
        self.keywords.delete_index(index_id)
        return self.metadata.delete_index(index_id)
