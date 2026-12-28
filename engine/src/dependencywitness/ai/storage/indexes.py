"""Versioned SQLite metadata store for local AI indexes and chunks."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dependencywitness.ai.exceptions import IndexStorageError

SCHEMA_VERSION = 1


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def supports_fts5() -> bool:
    """Return True if the bundled SQLite build supports FTS5."""
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("CREATE VIRTUAL TABLE _dw_fts_probe USING fts5(content)")
        return True
    except sqlite3.OperationalError:
        return False
    finally:
        conn.close()


@dataclass(frozen=True)
class IndexRecord:
    index_id: str
    investigation_id: str
    embedding_model: str
    dimension: int
    chunk_count: int
    created_at: str
    updated_at: str


class IndexMetadataStore:
    """Local SQLite registry for investigation indexes and chunk metadata."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_db(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS indexes (
                    index_id TEXT PRIMARY KEY,
                    investigation_id TEXT NOT NULL,
                    embedding_model TEXT NOT NULL,
                    dimension INTEGER NOT NULL,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chunks (
                    chunk_id TEXT PRIMARY KEY,
                    index_id TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    content TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    FOREIGN KEY (index_id) REFERENCES indexes(index_id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO schema_meta (key, value)
                VALUES ('version', ?)
                """,
                (str(SCHEMA_VERSION),),
            )

    def create_index(
        self,
        index_id: str,
        investigation_id: str,
        embedding_model: str,
        dimension: int,
    ) -> IndexRecord:
        if not index_id.strip() or not investigation_id.strip():
            raise IndexStorageError("index_id and investigation_id are required.")
        if dimension <= 0:
            raise IndexStorageError("Embedding dimension must be positive.")
        now = _now_iso()
        with closing(self._connect()) as conn, conn:
            try:
                conn.execute(
                    """
                    INSERT INTO indexes (
                        index_id, investigation_id, embedding_model,
                        dimension, chunk_count, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, 0, ?, ?)
                    """,
                    (index_id, investigation_id, embedding_model, dimension, now, now),
                )
            except sqlite3.IntegrityError as exc:
                raise IndexStorageError(f"Index already exists: {index_id}") from exc
        return IndexRecord(
            index_id=index_id,
            investigation_id=investigation_id,
            embedding_model=embedding_model,
            dimension=dimension,
            chunk_count=0,
            created_at=now,
            updated_at=now,
        )

    def get_index(self, index_id: str) -> IndexRecord | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM indexes WHERE index_id = ?", (index_id,)
            ).fetchone()
        if row is None:
            return None
        return IndexRecord(
            index_id=row["index_id"],
            investigation_id=row["investigation_id"],
            embedding_model=row["embedding_model"],
            dimension=row["dimension"],
            chunk_count=row["chunk_count"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def list_indexes(self) -> list[IndexRecord]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM indexes ORDER BY updated_at DESC, index_id ASC"
            ).fetchall()
        return [
            IndexRecord(
                index_id=row["index_id"],
                investigation_id=row["investigation_id"],
                embedding_model=row["embedding_model"],
                dimension=row["dimension"],
                chunk_count=row["chunk_count"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )
            for row in rows
        ]

    def upsert_chunks(
        self, index_id: str, chunks: list[tuple[str, str, str, dict[str, Any]]]
    ) -> int:
        """Insert or update ``(chunk_id, content_hash, content, metadata)`` rows."""
        if self.get_index(index_id) is None:
            raise IndexStorageError(f"Unknown index: {index_id}")
        now = _now_iso()
        with closing(self._connect()) as conn, conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO chunks (
                    chunk_id, index_id, content_hash, content, metadata_json
                ) VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        chunk_id,
                        index_id,
                        content_hash,
                        content,
                        json.dumps(metadata, sort_keys=True, ensure_ascii=True),
                    )
                    for chunk_id, content_hash, content, metadata in chunks
                ],
            )
            count = int(
                conn.execute(
                    "SELECT COUNT(*) FROM chunks WHERE index_id = ?", (index_id,)
                ).fetchone()[0]
            )
            conn.execute(
                "UPDATE indexes SET chunk_count = ?, updated_at = ? WHERE index_id = ?",
                (count, now, index_id),
            )
        return count

    def delete_index(self, index_id: str) -> bool:
        with closing(self._connect()) as conn, conn:
            cursor = conn.execute(
                "DELETE FROM indexes WHERE index_id = ?", (index_id,)
            )
            return cursor.rowcount > 0
