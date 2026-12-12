"""Questionary prompt wrapper (SPEC.md §6); answer history (§4, §11.3); editor (§7)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import questionary
from prompt_toolkit.history import FileHistory

from thought_record.storage import ENV_DIR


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


def history_path() -> Path:
    """Answer-history file: $THOUGHT_RECORD_DIR/history, else ~/.thought-record/history (§4)."""
    override = os.environ.get(ENV_DIR)
    root = Path(override) if override else Path.home() / ".thought-record"
    return root / "history"


def _answer_history() -> FileHistory:
    """FileHistory for prompt sessions; the file itself is created lazily on first answer."""
    path = history_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    return FileHistory(str(path))


def ask(question: str, hint: str | None = None, multiline: bool = False) -> str:
    """Ask one flow question (SPEC.md §6); Ctrl-C raises KeyboardInterrupt.

    The hint, when present, is shown as helper text under the question.
    With ``multiline=True`` lines are collected until a line containing only
    ``.``; the terminator line is not part of the answer. Empty answers are
    allowed and returned as ``""``. Answers are recorded in the answer
    history (§11.3) and recallable with arrow-up in later prompts.
    """
    history = _answer_history()
    if not multiline:
        answer = questionary.text(question, instruction=hint, history=history).ask()
        if answer is None:
            raise KeyboardInterrupt
        return answer
    lines: list[str] = []
    instruction = hint if hint is not None else _MULTILINE_HINT
    while True:
        line = questionary.text(question, instruction=instruction, history=history).ask()
        if line is None:
            raise KeyboardInterrupt
        if line.strip() == ".":
            return "\n".join(lines)
        lines.append(line)
        question = ""
        instruction = _MULTILINE_HINT


def ask_title() -> str:
    """Prompt for an entry title (SPEC.md §5); Ctrl-C raises KeyboardInterrupt."""
    answer = questionary.text("Title for this entry:", history=_answer_history()).ask()
    if answer is None:
        raise KeyboardInterrupt
    return answer


def review(prompt: str) -> str:
    """Review prompt, e.g. 'Save this entry? [Y/n/e]' (SPEC.md §6).

    Ctrl-C raises KeyboardInterrupt.
    """
    answer = questionary.text(prompt, history=_answer_history()).ask()
    if answer is None:
        raise KeyboardInterrupt
    return answer


def edit_text(text: str) -> str:
    """Open assembled text in the editor and return the edited text (SPEC.md §6, §7).

    Raises EditorNotFoundError when no editor is available; Ctrl-C in the
    editor raises KeyboardInterrupt.
    """
    editor = resolve_editor()
    with tempfile.NamedTemporaryFile(
        "w", prefix="thought-record-", suffix=".md", delete=False, encoding="utf-8"
    ) as f:
        f.write(text)
        tmp_path = Path(f.name)
    try:
        subprocess.run([editor, str(tmp_path)])
        return tmp_path.read_text(encoding="utf-8")
    finally:
        tmp_path.unlink(missing_ok=True)


def launch_editor(path: Path) -> int:
    """Open path in the resolved editor; return exit code (0 success, 1 editor-missing)."""
    try:
        editor = resolve_editor()
    except EditorNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return subprocess.run([editor, str(path)]).returncode
