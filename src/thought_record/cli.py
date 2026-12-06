import typer

import thought_record

app = typer.Typer()


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(thought_record.__version__)
        raise typer.Exit()


@app.callback()
def main(
    version: bool | None = typer.Option(
        None,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Print the version and exit.",
    ),
) -> None:
    """thought-record — a personal CLI journal for CBT-style thought records."""
