import re

import typer

import thought_record
from thought_record import storage

app = typer.Typer()


def _display_id(entry_id: str) -> str:
    """Render 20260714-143022 as 2026-07-14-143022 (SPEC.md §5 line format)."""
    return re.sub(r"^(\d{4})(\d{2})(\d{2})-(\d{6})", r"\1-\2-\3-\4", entry_id)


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


@app.command()
def list(
    limit: int = typer.Option(
        storage.DEFAULT_LIMIT,
        "--limit",
        help="Maximum number of entries to print (0 = all).",
    ),
) -> None:
    """List entries, newest first."""
    for entry in storage.list_entries(limit):
        stamp = entry.created.strftime("%Y-%m-%d %H:%M")
        typer.echo(f"{_display_id(entry.id)}  {stamp}  {entry.title}")


@app.command()
def show(id: str = typer.Argument(..., help="Full entry ID or unique prefix.")) -> None:
    """Print the raw Markdown file of an entry."""
    try:
        path = storage.entry_path(id)
    except (storage.EntryNotFoundError, storage.AmbiguousIdError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(path.read_text(encoding="utf-8"), nl=False)


@app.command()
def search(term: str = typer.Argument(..., help="Case-insensitive search term.")) -> None:
    """Search titles and bodies; print id, title, and matching line per hit."""
    hits = storage.search(term)
    if not hits:
        typer.echo(f"no entries matching {term!r}", err=True)
        raise typer.Exit(1)
    for hit in hits:
        typer.echo(f"{_display_id(hit.entry.id)}  {hit.entry.title}  {hit.line}")
