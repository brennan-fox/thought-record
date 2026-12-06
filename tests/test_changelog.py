from pathlib import Path

CHANGELOG_PATH = Path(__file__).parent.parent / "CHANGELOG.md"


def test_changelog_exists_and_has_unreleased_section() -> None:
    content = CHANGELOG_PATH.read_text()
    assert "# Changelog" in content
    assert "## [Unreleased]" in content
