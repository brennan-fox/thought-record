import re

import typer

import thought_record
from thought_record import flow, models, prompts, storage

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
    flow_name: str = typer.Option(
        "thought_record",
        "--flow",
        help="Flow to run (default: the packaged thought_record flow; "
        "~/.thought-record/flows/NAME.toml overrides it).",
    ),
) -> None:
    """Create a new entry: interactive Q&A flow, or --full for the editor template."""
    if full:
        _new_full(title)
        return
    _new_interactive(title, flow_name)


def _new_full(title: str | None) -> None:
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


def _new_interactive(title: str | None, flow_name: str) -> None:
    """Interactive flow: title prompt, runner, review + save prompt (SPEC.md §5–§6)."""
    try:
        resolved = flow.resolve_flow(flow_name)
    except (flow.FlowNotFoundError, flow.FlowValidationError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    try:
        if title is None:
            title = prompts.ask_title()
    except KeyboardInterrupt:
        raise typer.Exit(130) from None
    prompts.reset_llm_state()
    saved: list[models.Entry] = []

    def save(new_title: str, sections: dict[str, str]) -> models.Entry:
        entry = storage.create_entry(new_title, sections, flow=resolved.name)
        saved.append(entry)
        return entry

    try:
        code = flow.run_flow(
            resolved,
            title=title,
            ask=prompts.ask,
            print_fn=typer.echo,
            review=prompts.review,
            edit_text=prompts.edit_text,
            save=save,
        )
    except KeyboardInterrupt:
        raise typer.Exit(130) from None  # SPEC.md §5: Ctrl-C aborts, nothing written
    except prompts.EditorNotFoundError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    if code != 0:
        raise typer.Exit(code)
    if saved:
        entry = saved[0]
        typer.echo(f"saved {_display_id(entry.id)}  {storage.entry_path(entry.id)}")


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


@app.command("continue")
def continue_cmd(
    id: str = typer.Argument(..., help="Full entry ID or unique prefix."),
) -> None:
    """Resume a saved entry: re-ask only the sections that were left blank."""
    try:
        entry = storage.get_entry(id)
    except (storage.EntryNotFoundError, storage.AmbiguousIdError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    try:
        resolved = flow.resolve_flow(entry.flow)
    except (flow.FlowNotFoundError, flow.FlowValidationError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    blank = set(storage.blank_section_keys(entry))
    todo = [s.key for s in resolved.sections if s.key in blank or s.key not in entry.sections]
    if not todo:
        typer.echo("no blank sections")
        raise typer.Exit(0)
    prompts.reset_llm_state()
    saved: list[models.Entry] = []

    def save(title: str, sections: dict[str, str]) -> models.Entry:
        entry.title = title
        entry.sections = sections
        storage.save_entry(entry)  # bumps `updated`; `created` unchanged (SPEC.md §4)
        saved.append(entry)
        return entry

    try:
        code = flow.run_flow(
            resolved,
            title=entry.title,
            ask=prompts.ask,
            print_fn=typer.echo,
            review=prompts.review,
            edit_text=prompts.edit_text,
            save=save,
            prefilled=entry.sections,
        )
    except KeyboardInterrupt:
        raise typer.Exit(130) from None  # SPEC.md §5: Ctrl-C aborts, nothing written
    except prompts.EditorNotFoundError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    if code != 0:
        raise typer.Exit(code)
    if saved:
        typer.echo(f"saved {_display_id(entry.id)}  {storage.entry_path(entry.id)}")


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
