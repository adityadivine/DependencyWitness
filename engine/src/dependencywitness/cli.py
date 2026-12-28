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
    typer.echo("Foundation preview: historical analysis is not implemented yet.")
