import hashlib
import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from dependencywitness.cli import app
from dependencywitness.history import HistoryError, history


def test_history(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(tmp_path), *args]).decode().strip()

    git("init")
    git("config", "user.email", "fixture@example.invalid")
    git("config", "user.name", "Fixture")
    manifest = tmp_path / "package.json"
    first = b'{"dependencies":{"express":"^4.0.0"}}'
    manifest.write_bytes(first)
    git("add", "package.json")
    git("commit", "-m", "first")
    first_sha = git("rev-parse", "HEAD")
    manifest.write_text('{"dependencies":{"express":"^5.0.0"}}')
    git("commit", "-am", "second")
    git("rm", "package.json")
    git("commit", "-m", "remove")
    snapshots = history(tmp_path, package="express")
    assert len(snapshots) == 3
    assert snapshots[0].limitation
    assert snapshots[1].declarations[0]["range"] == "^5.0.0"
    assert snapshots[2].sha == first_sha
    assert snapshots[2].digest == hashlib.sha256(first).hexdigest()
    bounded = history(tmp_path, limit=1)
    assert len(bounded) == 1
    assert "History truncated" in bounded[0].limitation
    assert "History truncated" not in (snapshots[-1].limitation or "")
    with pytest.raises(HistoryError, match="No historical manifest"):
        history(tmp_path, "missing.json")
    with pytest.raises(HistoryError):
        history(tmp_path, "../package.json")
    with pytest.raises(HistoryError):
        history(tmp_path, limit=31)

    output = tmp_path / "investigation.json"
    schema = Path(__file__).resolve().parents[2] / "packages/contracts/schemas/investigation-v1.json"
    args = ["investigate", str(tmp_path), "express", "--output", str(output),
            "--schema", str(schema)]
    runner = CliRunner()
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    artifact = json.loads(output.read_text())
    assert len(artifact["snapshots"]) == 3
    assert artifact["findings"][0]["status"] == "inconclusive"
    assert str(tmp_path) not in output.read_text()
    original = output.read_bytes()
    assert runner.invoke(app, args).exit_code == 1
    assert output.read_bytes() == original

    database = tmp_path / "investigations.sqlite"
    store_args = ["store", str(output), str(database), "--schema", str(schema)]
    result = runner.invoke(app, store_args)
    assert result.exit_code == 0, result.output
    assert runner.invoke(app, store_args).exit_code == 1
    restored = tmp_path / "restored.json"
    restore_args = ["restore", str(database), artifact["id"], "--output", str(restored),
                    "--schema", str(schema)]
    result = runner.invoke(app, restore_args)
    assert result.exit_code == 0, result.output
    assert restored.read_bytes() == original
    assert runner.invoke(app, restore_args).exit_code == 1


def test_history_ignores_worktree_and_bounds_blobs(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(tmp_path), *args])

    git("init")
    git("config", "user.email", "fixture@example.invalid")
    git("config", "user.name", "Fixture")
    manifest = tmp_path / "package.json"
    manifest.write_bytes(b"x" * (1024 * 1024 + 1))
    git("add", "package.json")
    git("commit", "-m", "oversized")
    manifest.write_text("not JSON")
    git("commit", "-am", "invalid")
    manifest.write_text('{"dependencies":{"express":"^5"}}')
    snapshots = history(tmp_path, package="express")
    assert len(snapshots) == 2
    assert snapshots[0].limitation == "Invalid manifest declarations."
    assert snapshots[1].limitation == "Manifest exceeds 1 MiB."
    assert all(not item.declarations for item in snapshots)


def test_export_omits_private_references(tmp_path):
    from dependencywitness.artifact import investigate

    def git(*args):
        return subprocess.check_output(["git", "-C", str(tmp_path), *args])

    git("init")
    git("config", "user.email", "fixture@example.invalid")
    git("config", "user.name", "Fixture")
    git("remote", "add", "origin", "https://secret@example.invalid/private")
    manifest = tmp_path / "package.json"
    manifest.write_text(json.dumps({"dependencies": {"express": "file:/private/secret"}}))
    git("add", "package.json")
    git("commit", "-m", "fixture")
    artifact = investigate(tmp_path, "express", "package.json", 30)
    assert not artifact["snapshots"][0]["declarations"]
    assert artifact["findings"][0]["status"] == "inconclusive"
    assert "secret" not in json.dumps(artifact)
    assert str(tmp_path) not in json.dumps(artifact)
