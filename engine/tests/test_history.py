import hashlib
import json
from pathlib import Path
import subprocess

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
    assert len(history(tmp_path, limit=1)) == 1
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
