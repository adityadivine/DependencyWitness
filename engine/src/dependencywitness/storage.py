"""Versioned local storage for validated portable investigations."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

MAX_ARTIFACT_BYTES = 2 * 1024 * 1024


class StorageError(RuntimeError):
    pass


def save(database: Path, identity: str, payload: bytes) -> None:
    if len(payload) > MAX_ARTIFACT_BYTES:
        raise StorageError("Artifact too large.")
    with closing(sqlite3.connect(database, timeout=5)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            connection.execute(
                "CREATE TABLE investigations (id TEXT PRIMARY KEY, payload BLOB NOT NULL)"
            )
            connection.execute("PRAGMA user_version = 1")
        elif version != 1:
            raise StorageError("Unsupported database version.")
        connection.execute(
            "INSERT INTO investigations (id, payload) VALUES (?, ?)", (identity, payload)
        )


def load(database: Path, identity: str) -> bytes:
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro",
                                 uri=True, timeout=5)) as connection:
        if connection.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise StorageError("Unsupported database version.")
        row = connection.execute(
            "SELECT payload FROM investigations WHERE id = ? AND length(payload) <= ?",
            (identity, MAX_ARTIFACT_BYTES),
        ).fetchone()
        if row is None or not isinstance(row[0], bytes):
            raise StorageError("Artifact missing or invalid.")
        try:
            data = json.loads(row[0])
        except (ValueError, RecursionError) as exc:
            raise StorageError("Invalid stored JSON.") from exc
        if not isinstance(data, dict) or data.get("id") != identity:
            raise StorageError("Artifact identity mismatch.")
        return row[0]
