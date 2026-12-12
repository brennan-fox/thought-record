"""Flow loading and pure runner (SPEC.md §6).

This module never imports the prompter (questionary). Tests and the CLI inject
``ask``, ``print_fn``, ``review``, ``edit_text``, and ``save`` callables.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from datetime import datetime
from importlib.resources import files
from pathlib import Path
from typing import Callable

from thought_record.models import Entry, assemble, parse

# Allowed fields per SPEC.md §6 flow file schema.
_ALLOWED_FIELDS = {"key", "question", "hint", "multiline", "llm_hint", "llm_suggest"}
_SNAKE_CASE = re.compile(r"[a-z][a-z0-9_]*")


class FlowValidationError(ValueError):
    """Raised when a flow TOML file fails schema validation."""


class FlowNotFoundError(Exception):
    """No flow with the given name in the user flows dir or the packaged flows."""


def user_flows_dir() -> Path:
    """User flow directory: ~/.thought-record/flows/ (SPEC.md §4)."""
    return Path.home() / ".thought-record" / "flows"


def packaged_flows_dir() -> Path:
    """Directory of the flow TOML files shipped inside the package."""
    return Path(str(files("thought_record") / "flows"))


def resolve_flow(name: str) -> Flow:
    """Resolve a flow by name: user flows override the packaged defaults (SPEC.md §5)."""
    for directory in (user_flows_dir(), packaged_flows_dir()):
        path = directory / f"{name}.toml"
        if path.is_file():
            return load_flow(path)
    raise FlowNotFoundError(
        f"no flow named {name!r} (looked in {user_flows_dir()} and {packaged_flows_dir()})"
    )


@dataclass
class Section:
    key: str
    question: str
    hint: str | None = None
    multiline: bool = False
    llm_hint: bool = False
    llm_suggest: bool = False


@dataclass
class Flow:
    name: str
    sections: list[Section] = field(default_factory=list)


def load_flow(path: Path | str) -> Flow:
    """Load and validate a flow TOML file (SPEC.md §6).

    Validates: ``section`` array present, each section has required ``key`` +
    ``question``, keys are unique snake_case, unknown fields rejected, optional
    fields typed correctly. Raises :class:`FlowValidationError` on any violation.
    """
    path = Path(path)
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as exc:
        raise FlowValidationError(f"{path}: invalid TOML: {exc}") from exc

    raw_sections = data.get("section")
    if not isinstance(raw_sections, list) or not raw_sections:
        raise FlowValidationError(f"{path}: missing or empty 'section' array")

    sections: list[Section] = []
    seen_keys: set[str] = set()
    for i, raw in enumerate(raw_sections):
        prefix = f"{path}: section[{i}]"
        if not isinstance(raw, dict):
            raise FlowValidationError(f"{prefix}: must be a table")
        unknown = set(raw) - _ALLOWED_FIELDS
        if unknown:
            raise FlowValidationError(f"{prefix}: unknown field(s): {', '.join(sorted(unknown))}")
        key = raw.get("key")
        if not isinstance(key, str) or not key:
            raise FlowValidationError(f"{prefix}: 'key' is required and must be a non-empty string")
        if not _SNAKE_CASE.fullmatch(key):
            raise FlowValidationError(f"{prefix}: 'key' {key!r} must be snake_case")
        if key in seen_keys:
            raise FlowValidationError(f"{prefix}: duplicate key {key!r}")
        seen_keys.add(key)
        question = raw.get("question")
        if not isinstance(question, str) or not question:
            raise FlowValidationError(
                f"{prefix}: 'question' is required and must be a non-empty string"
            )
        hint = raw.get("hint")
        if hint is not None and not isinstance(hint, str):
            raise FlowValidationError(f"{prefix}: 'hint' must be a string")
        multiline = raw.get("multiline", False)
        if not isinstance(multiline, bool):
            raise FlowValidationError(f"{prefix}: 'multiline' must be a boolean")
        llm_hint = raw.get("llm_hint", False)
        if not isinstance(llm_hint, bool):
            raise FlowValidationError(f"{prefix}: 'llm_hint' must be a boolean")
        llm_suggest = raw.get("llm_suggest", False)
        if not isinstance(llm_suggest, bool):
            raise FlowValidationError(f"{prefix}: 'llm_suggest' must be a boolean")
        sections.append(
            Section(
                key=key,
                question=question,
                hint=hint,
                multiline=multiline,
                llm_hint=llm_hint,
                llm_suggest=llm_suggest,
            )
        )
    return Flow(name=path.stem, sections=sections)


def run_flow(
    flow: Flow,
    *,
    title: str,
    ask: Callable[[str, str | None, bool], str],
    print_fn: Callable[[str], None],
    review: Callable[[str], str],
    edit_text: Callable[[str], str],
    save: Callable[[str, dict[str, str]], Entry],
    prefilled: dict[str, str] | None = None,
) -> int:
    """Run the interactive flow (SPEC.md §6 runner semantics).

    Iterates sections in order calling ``ask(question, hint, multiline)``.
    Empty answers leave the section blank. Ctrl-C aborts with exit 130 and
    nothing written. After the last section the §4 Markdown entry is assembled
    and displayed, then the review loop runs until save or discard.

    ``prefilled`` seeds the section map (used by ``continue``): sections with a
    non-blank pre-filled answer are kept as-is and never re-asked; only blank
    or missing sections are asked, in flow order.

    Returns the exit code: 0 on save/discard, 130 on abort.
    """
    sections: dict[str, str] = dict(prefilled) if prefilled else {}
    try:
        for section in flow.sections:
            existing = sections.get(section.key, "")
            if existing.strip():
                continue
            answer = ask(section.question, section.hint, section.multiline)
            sections[section.key] = answer if answer else ""
    except KeyboardInterrupt:
        return 130

    markdown = _assemble_preview(title, flow.name, sections)
    print_fn(markdown)

    while True:
        choice = review("Save this entry? [Y/n/e]").strip().lower()
        if choice in ("", "y"):
            save(title, sections)
            return 0
        if choice == "n":
            return 0
        if choice == "e":
            markdown = edit_text(markdown)
            try:
                parsed = parse(markdown)
                title = parsed.title
                sections = parsed.sections
            except ValueError:
                print_fn("could not parse edited text — showing raw and re-asking")
            print_fn(markdown)
            continue
        # Unrecognized input: re-ask.


def _assemble_preview(title: str, flow_name: str, sections: dict[str, str]) -> str:
    """Build a display-only Markdown entry for the review step."""
    now = datetime.now()
    preview = Entry(
        id="preview",
        title=title,
        created=now,
        updated=now,
        flow=flow_name,
        sections=sections,
    )
    return assemble(preview)
