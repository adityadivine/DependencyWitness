import sqlite3

import pytest

from dependencywitness.storage import StorageError, load, save


def test_storage_reopen_and_duplicate(tmp_path):
    database = tmp_path / "local.sqlite"
    payload = b'{"id":"fixture"}'
    save(database, "fixture", payload)
    assert load(database, "fixture") == payload
    with pytest.raises(sqlite3.IntegrityError):
        save(database, "fixture", payload)
    assert load(database, "fixture") == payload
    with pytest.raises(StorageError):
        load(database, "missing")


def test_storage_version(tmp_path):
    database = tmp_path / "local.sqlite"
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA user_version = 99")
    with pytest.raises(StorageError):
        save(database, "fixture", b'{"id":"fixture"}')
    with pytest.raises(StorageError):
        load(database, "fixture")
