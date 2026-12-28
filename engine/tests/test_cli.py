from typer.testing import CliRunner

from dependencywitness.cli import app


def test_status() -> None:
    result = CliRunner().invoke(app, ["status"])
    assert result.exit_code == 0
    assert "Local Git history analysis available" in result.stdout
