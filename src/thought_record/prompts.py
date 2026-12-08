"""Questionary prompt wrapper (SPEC.md §6); editor resolution and launch (SPEC.md §7)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import questionary


class EditorNotFoundError(Exception):
    """No editor available: $EDITOR unset and nano not on PATH (SPEC.md §7)."""


def resolve_editor() -> str:
    """Editor command per SPEC.md §7: $EDITOR if set, else nano if found on PATH."""
    editor = os.environ.get("EDITOR")
    if editor:
        return editor
    nano = shutil.which("nano")
    if nano:
        return nano
    raise EditorNotFoundError("set $EDITOR or install nano")


_MULTILINE_HINT = "end with a line containing only `.`"


def ask(question: str, hint: str | None = None, multiline: bool = False) -> str:
    """Ask one flow question (SPEC.md §6); Ctrl-C raises KeyboardInterrupt.

    The hint, when present, is shown as helper text under the question.
    With ``multiline=True`` lines are collected until a line containing only
    ``.``; the terminator line is not part of the answer. Empty answers are
    allowed and returned as ``""``.
    """
    if not multiline:
        answer = questionary.text(question, instruction=hint).ask()
        if answer is None:
            raise KeyboardInterrupt
        return answer
    lines: list[str] = []
    instruction = hint if hint is not None else _MULTILINE_HINT
    while True:
        line = questionary.text(question, instruction=instruction).ask()
        if line is None:
            raise KeyboardInterrupt
        if line.strip() == ".":
            return "\n".join(lines)
        lines.append(line)
        question = ""
        instruction = _MULTILINE_HINT


def ask_title() -> str:
    """Prompt for an entry title (SPEC.md §5); Ctrl-C raises KeyboardInterrupt."""
    answer = questionary.text("Title for this entry:").ask()
    if answer is None:
        raise KeyboardInterrupt
    return answer


def launch_editor(path: Path) -> int:
    """Open path in the resolved editor; return exit code (0 success, 1 editor-missing)."""
    try:
        editor = resolve_editor()
    except EditorNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return subprocess.run([editor, str(path)]).returncode
