"""SQLite checkpoint persistence for resumable agentic investigations."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from dependencywitness.ai.agents.state import InvestigationState


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class CheckpointStore:
    """Persist and reload ``InvestigationState`` snapshots in SQLite."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS agent_checkpoints (
                    investigation_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def save(self, state: InvestigationState) -> None:
        now = _now_iso()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO agent_checkpoints (
                    investigation_id, status, state_json, updated_at
                ) VALUES (?, ?, ?, ?)
                """,
                (
                    state.investigation_id,
                    state.status,
                    json.dumps(state.to_dict(), sort_keys=True, ensure_ascii=True),
                    now,
                ),
            )

    def load(self, investigation_id: str) -> InvestigationState | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT state_json FROM agent_checkpoints WHERE investigation_id = ?",
                (investigation_id,),
            ).fetchone()
        if row is None:
            return None
        return InvestigationState.from_dict(json.loads(row["state_json"]))

    def list_all(self) -> list[InvestigationState]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT state_json FROM agent_checkpoints ORDER BY updated_at DESC"
            ).fetchall()
        return [InvestigationState.from_dict(json.loads(row["state_json"])) for row in rows]

    def delete(self, investigation_id: str) -> bool:
        with closing(self._connect()) as conn, conn:
            cursor = conn.execute(
                "DELETE FROM agent_checkpoints WHERE investigation_id = ?",
                (investigation_id,),
            )
            return cursor.rowcount > 0
