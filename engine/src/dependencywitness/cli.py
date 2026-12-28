import json
from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(help="DependencyWitness local analysis engine.", no_args_is_help=True)


@app.command()
def version() -> None:
    """Print the installed engine version."""
    from importlib.metadata import version as installed_version

    typer.echo(installed_version("dependencywitness"))


@app.command()
def status() -> None:
    """Report the current engine capability."""
    typer.echo("Local Git history analysis available; runtime experiments unavailable.")


@app.command()
def investigate(
    repository: Path,
    package: str,
    output: Annotated[Path, typer.Option(help="New JSON output file.")],
    schema: Annotated[Path, typer.Option(help="Canonical investigation-v1.json schema.")],
    manifest: str = "package.json",
    limit: Annotated[int, typer.Option(min=1, max=30)] = 30,
) -> None:
    """Export historical declarations without executing repository code."""
    from jsonschema import ValidationError

    from dependencywitness.artifact import investigate as build
    from dependencywitness.contracts import (
        check_historical_references,
        validate_investigation,
    )
    from dependencywitness.history import HistoryError

    try:
        data = build(repository, package, manifest, limit)
        validate_investigation(data, json.loads(schema.read_text(encoding="utf-8")))
        errors = check_historical_references(data)
        if errors:
            raise HistoryError("Artifact contains invalid references.")
        encoded = json.dumps(data, ensure_ascii=True, indent=2).encode("utf-8")
        if len(encoded) > 2 * 1024 * 1024:
            raise HistoryError("Artifact exceeds browser import limit.")
        with output.open("xb") as stream:
            stream.write(encoded)
    except (HistoryError, OSError, ValueError, RecursionError, ValidationError) as exc:
        typer.echo(f"Investigation failed: {type(exc).__name__}", err=True)
        raise typer.Exit(1) from exc
    typer.echo("Investigation exported.")


@app.command()
def store(
    artifact: Path,
    database: Path,
    schema: Annotated[Path, typer.Option()],
) -> None:
    """Validate and persist a portable investigation in SQLite."""
    import sqlite3

    from jsonschema import ValidationError

    from dependencywitness.contracts import (
        check_historical_references,
        validate_investigation,
    )
    from dependencywitness.storage import MAX_ARTIFACT_BYTES, StorageError, save

    try:
        with artifact.open("rb") as stream:
            payload = stream.read(MAX_ARTIFACT_BYTES + 1)
        if len(payload) > MAX_ARTIFACT_BYTES:
            raise StorageError("Artifact too large.")
        data = json.loads(payload)
        validate_investigation(data, json.loads(schema.read_text(encoding="utf-8")))
        if check_historical_references(data):
            raise StorageError("Invalid artifact references.")
        save(database, data["id"], payload)
    except (OSError, ValueError, RecursionError, ValidationError, sqlite3.Error, StorageError) as exc:
        typer.echo(f"Storage failed: {type(exc).__name__}", err=True)
        raise typer.Exit(1) from exc
    typer.echo("Investigation stored.")


@app.command()
def restore(
    database: Path,
    identity: str,
    output: Annotated[Path, typer.Option()],
    schema: Annotated[Path, typer.Option()],
) -> None:
    """Restore and revalidate an investigation without overwriting files."""
    import sqlite3

    from jsonschema import ValidationError

    from dependencywitness.contracts import (
        check_historical_references,
        validate_investigation,
    )
    from dependencywitness.storage import StorageError, load

    try:
        payload = load(database, identity)
        data = json.loads(payload)
        validate_investigation(data, json.loads(schema.read_text(encoding="utf-8")))
        if check_historical_references(data):
            raise StorageError("Invalid artifact references.")
        with output.open("xb") as stream:
            stream.write(payload)
    except (OSError, ValueError, RecursionError, ValidationError, sqlite3.Error, StorageError) as exc:
        typer.echo(f"Restore failed: {type(exc).__name__}", err=True)
        raise typer.Exit(1) from exc
    typer.echo("Investigation restored.")
