"""Entry dataclass, frontmatter serialize/parse, Markdown assembly (SPEC.md §4)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

# Section key -> template heading (SPEC.md §4).
SECTION_HEADINGS: dict[str, str] = {
    "situation": "Situation",
    "automatic_thoughts": "Automatic thoughts",
    "emotions": "Emotions (0-100)",
    "evidence_for": "Evidence for",
    "evidence_against": "Evidence against",
    "balanced_thought": "Balanced thought",
}

_HEADING_TO_KEY = {heading: key for key, heading in SECTION_HEADINGS.items()}


@dataclass
class Entry:
    id: str
    title: str
    created: datetime
    updated: datetime
    tags: list[str] = field(default_factory=list)
    flow: str = "thought_record"
    sections: dict[str, str] = field(default_factory=dict)


def frontmatter(entry: Entry) -> str:
    """Serialize entry metadata as a YAML frontmatter block (with --- fences)."""
    tags = ", ".join(entry.tags)
    return "\n".join(
        [
            "---",
            f"id: {entry.id}",
            f"title: {entry.title}",
            f"created: {entry.created.isoformat(timespec='seconds')}",
            f"updated: {entry.updated.isoformat(timespec='seconds')}",
            f"tags: [{tags}]",
            f"flow: {entry.flow}",
            "---",
        ]
    )


def parse_frontmatter(text: str) -> dict[str, Any]:
    """Parse a frontmatter block (fences optional) into typed metadata values."""
    lines = text.strip().splitlines()
    if lines and lines[0] == "---":
        lines = lines[1:]
    if lines and lines[-1] == "---":
        lines = lines[:-1]
    raw = {}
    for line in lines:
        key, _, value = line.partition(":")
        raw[key.strip()] = value.strip()
    return {
        "id": raw["id"],
        "title": raw["title"],
        "created": datetime.fromisoformat(raw["created"]),
        "updated": datetime.fromisoformat(raw["updated"]),
        "tags": _parse_tags(raw.get("tags", "[]")),
        "flow": raw.get("flow", "thought_record"),
    }


def _parse_tags(value: str) -> list[str]:
    inner = value.strip().removeprefix("[").removesuffix("]")
    return [tag.strip() for tag in inner.split(",") if tag.strip()]


def empty_sections() -> dict[str, str]:
    """Blank section map covering every §4 template heading (used by `new --full`)."""
    return {key: "" for key in SECTION_HEADINGS}


def assemble(entry: Entry) -> str:
    """Assemble the full Markdown document: frontmatter + one section per key."""
    parts = [frontmatter(entry), ""]
    for key, text in entry.sections.items():
        heading = SECTION_HEADINGS.get(key, key.replace("_", " "))
        parts.extend([f"## {heading}", text, ""])
    return "\n".join(parts).rstrip() + "\n"


def parse(markdown: str) -> Entry:
    """Parse a Markdown document (frontmatter + ## sections) back into an Entry."""
    text = markdown.strip()
    if not text.startswith("---"):
        raise ValueError("missing frontmatter block")
    try:
        end = text.index("\n---", 3)
    except ValueError:
        raise ValueError("unterminated frontmatter block") from None
    meta = parse_frontmatter(text[: end + 4])
    body = text[end + 4 :]
    sections: dict[str, str] = {}
    key: str | None = None
    lines: list[str] = []
    for line in body.splitlines():
        if line.startswith("## "):
            if key is not None:
                sections[key] = "\n".join(lines).strip()
            heading = line[3:].strip()
            key = _HEADING_TO_KEY.get(heading, heading.replace(" ", "_"))
            lines = []
        elif key is not None:
            lines.append(line)
    if key is not None:
        sections[key] = "\n".join(lines).strip()
    return Entry(sections=sections, **meta)
