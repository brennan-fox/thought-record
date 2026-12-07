import re

import typer

import thought_record
from thought_record import models, prompts, storage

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
def new(
    title: str | None = typer.Argument(None, help="Entry title; prompted when omitted."),
    full: bool = typer.Option(
        False, "--full", help="Assemble the empty template and open it in the editor."
    ),
) -> None:
    """Create a new entry (v0.1: only --full is implemented)."""
    if not full:
        typer.echo("interactive `new` lands in v0.2 — use `thought-record new --full`", err=True)
        raise typer.Exit(1)
    try:
        prompts.resolve_editor()
    except prompts.EditorNotFoundError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    try:
        if title is None:
            title = prompts.ask_title()
    except KeyboardInterrupt:
        raise typer.Exit(130) from None
    entry = storage.create_entry(title, models.empty_sections())
    path = storage.entry_path(entry.id)
    try:
        code = prompts.launch_editor(path)
    except KeyboardInterrupt:
        path.unlink(missing_ok=True)  # SPEC.md §5: Ctrl-C aborts, nothing written
        raise typer.Exit(130) from None
    if code != 0:
        raise typer.Exit(code)
    typer.echo(f"saved {_display_id(entry.id)}  {path}")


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


@app.command()
def edit(id: str = typer.Argument(..., help="Full entry ID or unique prefix.")) -> None:
    """Open an entry in the editor; changes persist on editor exit (SPEC.md §5, §7)."""
    try:
        path = storage.entry_path(id)
    except (storage.EntryNotFoundError, storage.AmbiguousIdError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    try:
        code = prompts.launch_editor(path)
    except KeyboardInterrupt:
        raise typer.Exit(130) from None
    if code != 0:
        raise typer.Exit(code)
