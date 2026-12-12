from datetime import datetime
from pathlib import Path

import pytest

from thought_record.storage import (
    AmbiguousIdError,
    EntryNotFoundError,
    blank_section_keys,
    create_entry,
    entries_dir,
    get_entry,
    list_entries,
    resolve_id,
    save_entry,
    search,
    slugify,
)


@pytest.fixture(autouse=True)
def entries(tmp_path, monkeypatch) -> Path:
    dir_ = tmp_path / "entries"
    monkeypatch.setenv("THOUGHT_RECORD_DIR", str(dir_))
    return dir_


def _sections() -> dict[str, str]:
    return {
        "situation": "At dinner with friends.",
        "automatic_thoughts": "Everyone thinks I'm boring.",
        "emotions": "Sadness 70",
        "evidence_for": "I spoke little.",
        "evidence_against": "They asked me questions.",
        "balanced_thought": "I was quiet, not boring.",
    }


def test_entries_dir_env_override(entries) -> None:
    assert entries_dir() == entries


def test_entries_dir_default(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("THOUGHT_RECORD_DIR")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert entries_dir() == tmp_path / ".thought-record" / "entries"


def test_directory_created_on_first_write(entries) -> None:
    assert not entries.exists()
    create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    assert entries.is_dir()
    assert len(list(entries.glob("*.md"))) == 1


def test_slugify_rules() -> None:
    assert slugify("My Evening!") == "my-evening"
    assert slugify("Hello,  World!") == "hello-world"
    assert slugify("already-slugged") == "already-slugged"


def test_slugify_truncates_to_40_chars() -> None:
    slug = slugify("a" * 50 + " tail")
    assert len(slug) == 40
    assert slug == "a" * 40


def test_create_entry_filename_and_frontmatter(entries) -> None:
    entry = create_entry("My Evening!", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    path = entries / "20260714-143022-my-evening.md"
    assert path.is_file()
    assert entry.id == "20260714-143022"
    assert path.read_text(encoding="utf-8").startswith(
        "---\n"
        "id: 20260714-143022\n"
        "title: My Evening!\n"
        "created: 2026-07-14T14:30:22\n"
        "updated: 2026-07-14T14:30:22\n"
        "tags: []\n"
        "flow: thought_record\n"
        "---\n"
    )


def test_same_second_collision_appends_suffix(entries) -> None:
    now = datetime(2026, 7, 14, 14, 30, 22)
    first = create_entry("My evening", _sections(), now=now)
    second = create_entry("My evening", _sections(), now=now)
    third = create_entry("My evening", _sections(), now=now)
    assert first.id == "20260714-143022"
    assert second.id == "20260714-143022-2"
    assert third.id == "20260714-143022-3"
    assert (entries / "20260714-143022-my-evening.md").is_file()
    assert (entries / "20260714-143022-2-my-evening.md").is_file()
    assert (entries / "20260714-143022-3-my-evening.md").is_file()


def test_resolve_id_full_id_and_unique_prefix(entries) -> None:
    a = create_entry("First", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    b = create_entry("Second", _sections(), now=datetime(2026, 7, 14, 15, 0, 0))
    assert resolve_id(a.id) == a.id
    assert resolve_id(b.id) == b.id
    assert resolve_id("20260714-1430") == a.id
    assert resolve_id("20260714-15") == b.id


def test_resolve_id_ambiguous_and_not_found(entries) -> None:
    now = datetime(2026, 7, 14, 14, 30, 22)
    create_entry("One", _sections(), now=now)
    create_entry("Two", _sections(), now=now)
    with pytest.raises(AmbiguousIdError):
        resolve_id("20260714-143022")
    with pytest.raises(EntryNotFoundError):
        resolve_id("19990101-000000")


def test_write_read_round_trip_yields_equal_entry(entries) -> None:
    entry = create_entry(
        "My evening", _sections(), tags=["personal"], now=datetime(2026, 7, 14, 14, 30, 22)
    )
    assert get_entry(entry.id) == entry
    assert get_entry("20260714-14") == entry


def test_save_entry_overwrites_file(entries) -> None:
    entry = create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    entry.sections["balanced_thought"] = "Edited."
    save_entry(entry)
    saved = get_entry(entry.id)
    assert saved.sections["balanced_thought"] == "Edited."
    assert saved.updated > entry.created


def test_list_entries_newest_first_and_limit(entries) -> None:
    create_entry("Old", _sections(), now=datetime(2026, 7, 14, 10, 0, 0))
    create_entry("Mid", _sections(), now=datetime(2026, 7, 14, 12, 0, 0))
    create_entry("New", _sections(), now=datetime(2026, 7, 14, 14, 0, 0))
    assert [e.title for e in list_entries(0)] == ["New", "Mid", "Old"]
    assert [e.title for e in list_entries(2)] == ["New", "Mid"]
    assert len(list_entries()) == 3


def test_blank_section_keys_detects_missing_and_blank(entries) -> None:
    entry = create_entry(
        "My evening",
        {"situation": "At dinner.", "emotions": "  \n ", "balanced_thought": "OK."},
        now=datetime(2026, 7, 14, 14, 30, 22),
    )
    assert blank_section_keys(entry) == ["emotions"]
    assert blank_section_keys(create_entry("Full", _sections(), now=datetime(2026, 7, 14))) == []


def test_search_case_insensitive_over_title_and_body(entries) -> None:
    create_entry("My Evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    title_hits = search("EVENING")
    assert len(title_hits) == 1
    assert title_hits[0].entry.title == "My Evening"
    assert title_hits[0].line == "My Evening"
    body_hits = search("BORING")
    assert {h.line for h in body_hits} == {
        "Everyone thinks I'm boring.",
        "I was quiet, not boring.",
    }
    assert search("no-such-term") == []
