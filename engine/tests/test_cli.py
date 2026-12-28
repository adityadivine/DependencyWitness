from typer.testing import CliRunner

from dependencywitness.cli import app


def test_status() -> None:
    result = CliRunner().invoke(app, ["status"])
    assert result.exit_code == 0
    assert "not implemented yet" in result.stdout
