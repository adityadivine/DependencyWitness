"""Versioned SQLite persistence for local AI conversations and citations."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

SCHEMA_VERSION = 1


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


@dataclass(frozen=True)
class ConversationRecord:
    conversation_id: str
    investigation_id: str
    title: str
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class MessageRecord:
    message_id: str
    conversation_id: str
    role: str
    content: str
    citations: list[dict[str, Any]]
    created_at: str


class ConversationStore:
    """Local SQLite store for AI conversations and validated citation metadata."""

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
                CREATE TABLE IF NOT EXISTS conversations (
                    conversation_id TEXT PRIMARY KEY,
                    investigation_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    message_id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    citations_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id)
                        REFERENCES conversations(conversation_id) ON DELETE CASCADE
                )
                """
            )

    def create_conversation(
        self,
        investigation_id: str,
        title: str,
        *,
        conversation_id: str | None = None,
    ) -> ConversationRecord:
        cid = conversation_id or f"conv-{uuid4().hex[:12]}"
        now = _now_iso()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO conversations (
                    conversation_id, investigation_id, title, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (cid, investigation_id, title[:120], now, now),
            )
        return ConversationRecord(
            conversation_id=cid,
            investigation_id=investigation_id,
            title=title[:120],
            created_at=now,
            updated_at=now,
        )

    def append_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        *,
        citations: list[dict[str, Any]] | None = None,
    ) -> MessageRecord:
        if role not in ("user", "assistant", "system"):
            raise ValueError("Unsupported message role.")
        mid = f"msg-{uuid4().hex[:12]}"
        now = _now_iso()
        citation_list = citations or []
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO messages (
                    message_id, conversation_id, role, content, citations_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    mid,
                    conversation_id,
                    role,
                    content,
                    json.dumps(citation_list, ensure_ascii=True),
                    now,
                ),
            )
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE conversation_id = ?",
                (now, conversation_id),
            )
        return MessageRecord(
            message_id=mid,
            conversation_id=conversation_id,
            role=role,
            content=content,
            citations=citation_list,
            created_at=now,
        )

    def get_conversation(
        self, conversation_id: str
    ) -> tuple[ConversationRecord, list[MessageRecord]] | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM conversations WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()
            if row is None:
                return None
            msg_rows = conn.execute(
                """
                SELECT * FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at ASC, rowid ASC
                """,
                (conversation_id,),
            ).fetchall()
        record = ConversationRecord(
            conversation_id=row["conversation_id"],
            investigation_id=row["investigation_id"],
            title=row["title"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
        messages: list[MessageRecord] = []
        for mrow in msg_rows:
            try:
                cits = json.loads(mrow["citations_json"])
            except ValueError:
                cits = []
            messages.append(
                MessageRecord(
                    message_id=mrow["message_id"],
                    conversation_id=mrow["conversation_id"],
                    role=mrow["role"],
                    content=mrow["content"],
                    citations=cits if isinstance(cits, list) else [],
                    created_at=mrow["created_at"],
                )
            )
        return record, messages

    def list_conversations(self) -> list[ConversationRecord]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM conversations ORDER BY updated_at DESC, conversation_id ASC"
            ).fetchall()
        return [
            ConversationRecord(
                conversation_id=row["conversation_id"],
                investigation_id=row["investigation_id"],
                title=row["title"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )
            for row in rows
        ]

    def delete_conversation(self, conversation_id: str) -> bool:
        with closing(self._connect()) as conn, conn:
            cursor = conn.execute(
                "DELETE FROM conversations WHERE conversation_id = ?",
                (conversation_id,),
            )
            return cursor.rowcount > 0
