"""Editor resolution and launch (SPEC.md §7); questionary prompts land in v0.2."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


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


def launch_editor(path: Path) -> int:
    """Open path in the resolved editor; return exit code (0 success, 1 editor-missing)."""
    try:
        editor = resolve_editor()
    except EditorNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return subprocess.run([editor, str(path)]).returncode
