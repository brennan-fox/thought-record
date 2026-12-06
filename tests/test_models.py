from datetime import datetime

import pytest

from thought_record.models import Entry, assemble, frontmatter, parse, parse_frontmatter


def _sample_entry() -> Entry:
    return Entry(
        id="2026-07-14-143022",
        title="My evening",
        created=datetime(2026, 7, 14, 14, 30, 22),
        updated=datetime(2026, 7, 14, 14, 30, 22),
        tags=[],
        flow="thought_record",
        sections={
            "situation": "At dinner with friends.",
            "automatic_thoughts": "Everyone thinks I'm boring.",
            "emotions": "Sadness 70",
            "evidence_for": "I spoke little.",
            "evidence_against": "They asked me questions.",
            "balanced_thought": "I was quiet, not boring.",
        },
    )


def test_frontmatter_matches_spec_section_4() -> None:
    assert frontmatter(_sample_entry()) == (
        "---\n"
        "id: 2026-07-14-143022\n"
        "title: My evening\n"
        "created: 2026-07-14T14:30:22\n"
        "updated: 2026-07-14T14:30:22\n"
        "tags: []\n"
        "flow: thought_record\n"
        "---"
    )


def test_assemble_matches_spec_template() -> None:
    assert assemble(_sample_entry()) == (
        "---\n"
        "id: 2026-07-14-143022\n"
        "title: My evening\n"
        "created: 2026-07-14T14:30:22\n"
        "updated: 2026-07-14T14:30:22\n"
        "tags: []\n"
        "flow: thought_record\n"
        "---\n"
        "\n"
        "## Situation\n"
        "At dinner with friends.\n"
        "\n"
        "## Automatic thoughts\n"
        "Everyone thinks I'm boring.\n"
        "\n"
        "## Emotions (0-100)\n"
        "Sadness 70\n"
        "\n"
        "## Evidence for\n"
        "I spoke little.\n"
        "\n"
        "## Evidence against\n"
        "They asked me questions.\n"
        "\n"
        "## Balanced thought\n"
        "I was quiet, not boring.\n"
    )


def test_frontmatter_round_trip() -> None:
    entry = _sample_entry()
    entry.tags = ["work", "anxiety"]
    meta = parse_frontmatter(frontmatter(entry))
    assert meta == {
        "id": entry.id,
        "title": entry.title,
        "created": entry.created,
        "updated": entry.updated,
        "tags": ["work", "anxiety"],
        "flow": entry.flow,
    }
    assert "tags: [work, anxiety]" in frontmatter(entry)


def test_assemble_parse_round_trip_yields_equal_entry() -> None:
    entry = _sample_entry()
    assert parse(assemble(entry)) == entry


def test_parse_handles_multiline_section_body() -> None:
    entry = _sample_entry()
    entry.sections["evidence_for"] = "Line one.\nLine two."
    parsed = parse(assemble(entry))
    assert parsed.sections["evidence_for"] == "Line one.\nLine two."
    assert parsed == entry


def test_parse_unterminated_frontmatter_raises() -> None:
    with pytest.raises(ValueError, match="unterminated frontmatter block"):
        parse("---\nid: 20260714-143022\ntitle: No closing fence\n")


def test_unknown_section_key_round_trips() -> None:
    entry = _sample_entry()
    entry.sections["custom_notes"] = "Free-form."
    assert parse(assemble(entry)) == entry
