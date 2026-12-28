"""SQLite FTS5 keyword index with safe query sanitization and BM25 ranking."""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dependencywitness.ai.exceptions import IndexStorageError

_QUERY_TOKEN = re.compile(r"[A-Za-z0-9_./:@-]+")


@dataclass(frozen=True)
class KeywordHit:
    chunk_id: str
    score: float
    content: str
    metadata: dict[str, Any]


def sanitize_fts_query(query: str) -> str:
    """Turn arbitrary user input into a safe quoted OR FTS5 MATCH expression."""
    tokens = _QUERY_TOKEN.findall(query or "")
    if not tokens:
        return ""
    return " OR ".join('"' + token.replace('"', "") + '"' for token in tokens[:32])


class KeywordStore:
    """Persistent SQLite FTS5 keyword search index."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        try:
            with closing(self._connect()) as conn, conn:
                conn.execute(
                    """
                    CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                        chunk_id UNINDEXED,
                        index_id UNINDEXED,
                        content,
                        metadata_json UNINDEXED
                    )
                    """
                )
        except sqlite3.OperationalError as exc:
            raise IndexStorageError("SQLite FTS5 is unavailable in this Python build.") from exc

    def upsert(
        self, index_id: str, rows: list[tuple[str, str, dict[str, Any]]]
    ) -> None:
        """Upsert ``(chunk_id, content, metadata)`` entries into FTS5."""
        if not rows:
            return
        with closing(self._connect()) as conn, conn:
            conn.executemany(
                "DELETE FROM chunks_fts WHERE chunk_id = ? AND index_id = ?",
                [(chunk_id, index_id) for chunk_id, _, _ in rows],
            )
            conn.executemany(
                """
                INSERT INTO chunks_fts (chunk_id, index_id, content, metadata_json)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (
                        chunk_id,
                        index_id,
                        content,
                        json.dumps(metadata, sort_keys=True, ensure_ascii=True),
                    )
                    for chunk_id, content, metadata in rows
                ],
            )

    def delete_index(self, index_id: str) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM chunks_fts WHERE index_id = ?", (index_id,))

    def search(
        self, index_id: str, query: str, *, limit: int = 30
    ) -> list[KeywordHit]:
        expression = sanitize_fts_query(query)
        if not expression or limit <= 0:
            return []
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT chunk_id, content, metadata_json, bm25(chunks_fts) AS rank
                FROM chunks_fts
                WHERE chunks_fts MATCH ? AND index_id = ?
                ORDER BY rank ASC, chunk_id ASC
                LIMIT ?
                """,
                (expression, index_id, limit),
            ).fetchall()
        hits: list[KeywordHit] = []
        for row in rows:
            try:
                metadata = json.loads(row["metadata_json"])
            except ValueError:
                metadata = {}
            # SQLite bm25() is lower-is-better (often negative); negate for scoring.
            hits.append(
                KeywordHit(
                    chunk_id=row["chunk_id"],
                    score=-float(row["rank"]),
                    content=row["content"],
                    metadata=metadata if isinstance(metadata, dict) else {},
                )
            )
        return hits
