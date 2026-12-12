"""Entry CRUD on disk, ID resolution, search (SPEC.md §4)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from thought_record.models import Entry, assemble, parse

ENV_DIR = "THOUGHT_RECORD_DIR"
DEFAULT_LIMIT = 20


class EntryNotFoundError(Exception):
    """No entry matches the given ID or prefix."""


class AmbiguousIdError(Exception):
    """More than one entry matches the given ID prefix."""


@dataclass
class SearchHit:
    entry: Entry
    line: str


def entries_dir() -> Path:
    """Entries directory: $THOUGHT_RECORD_DIR if set, else ~/.thought-record/entries/."""
    override = os.environ.get(ENV_DIR)
    return Path(override) if override else Path.home() / ".thought-record" / "entries"


def slugify(title: str) -> str:
    """Title -> slug: lowercase, non-alphanumerics -> '-', max 40 chars."""
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:40].strip("-")


def new_id(now: datetime | None = None) -> str:
    """Entry ID: YYYYMMDD-HHMMSS local time."""
    return (now or datetime.now()).strftime("%Y%m%d-%H%M%S")


def _all_paths() -> list[Path]:
    dir_ = entries_dir()
    if not dir_.is_dir():
        return []
    return sorted(dir_.glob("*.md"))


def _read(path: Path) -> Entry:
    return parse(path.read_text(encoding="utf-8"))


def _index() -> dict[str, Path]:
    return {_read(path).id: path for path in _all_paths()}


def create_entry(
    title: str,
    sections: dict[str, str],
    *,
    flow: str = "thought_record",
    tags: list[str] | None = None,
    now: datetime | None = None,
) -> Entry:
    """Create an entry and write its file (directory created on first write)."""
    now = now or datetime.now()
    base_id = new_id(now)
    dir_ = entries_dir()
    dir_.mkdir(parents=True, exist_ok=True)
    existing = set(_index())
    entry_id = base_id
    suffix = 1
    while entry_id in existing:
        suffix += 1
        entry_id = f"{base_id}-{suffix}"
    entry = Entry(
        id=entry_id,
        title=title,
        created=now,
        updated=now,
        tags=list(tags or []),
        flow=flow,
        sections=dict(sections),
    )
    path = dir_ / f"{entry_id}-{slugify(title)}.md"
    path.write_text(assemble(entry), encoding="utf-8")
    return entry


def resolve_id(query: str) -> str:
    """Resolve a full ID or unique prefix to an entry ID."""
    matches = sorted(eid for eid in _index() if eid.startswith(query))
    if not matches:
        raise EntryNotFoundError(f"no entry matching {query!r}")
    if len(matches) > 1:
        raise AmbiguousIdError(f"ambiguous id {query!r}: matches {', '.join(matches)}")
    return matches[0]


def entry_path(query: str) -> Path:
    """File path of the entry matching a full ID or unique prefix."""
    return _index()[resolve_id(query)]


def get_entry(query: str) -> Entry:
    """Read the entry matching a full ID or unique prefix."""
    return _read(entry_path(query))


def blank_section_keys(entry: Entry) -> list[str]:
    """Keys of the entry's sections that are missing or blank (issue #14)."""
    return [key for key, text in entry.sections.items() if not text.strip()]


def save_entry(entry: Entry) -> Path:
    """Overwrite an existing entry's file (used by edit); bumps `updated`."""
    entry.updated = datetime.now()
    path = entry_path(entry.id)
    path.write_text(assemble(entry), encoding="utf-8")
    return path


def list_entries(limit: int = DEFAULT_LIMIT) -> list[Entry]:
    """All entries, newest first; limit 0 means all."""
    entries = [_read(path) for path in _all_paths()]
    entries.sort(key=lambda e: e.id, reverse=True)
    return entries if limit <= 0 else entries[:limit]


def search(term: str) -> list[SearchHit]:
    """Case-insensitive substring search over title + body; one hit per matching line."""
    needle = term.lower()
    hits: list[SearchHit] = []
    for entry in list_entries(0):
        if needle in entry.title.lower():
            hits.append(SearchHit(entry, entry.title))
        for text in entry.sections.values():
            for line in text.splitlines():
                if needle in line.lower():
                    hits.append(SearchHit(entry, line.strip()))
    return hits
