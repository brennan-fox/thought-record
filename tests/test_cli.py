import re
import shutil
import subprocess
from datetime import datetime
from importlib import import_module
from pathlib import Path

import pytest
from typer.testing import CliRunner

import thought_record
from thought_record.cli import app
from thought_record.storage import create_entry

runner = CliRunner()


@pytest.fixture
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


def test_app_imports_and_version() -> None:
    assert app is not None
    assert re.fullmatch(r"\d+\.\d+\.\d+", thought_record.__version__)


def test_help_exits_zero() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "thought-record" in result.output


def test_version_flag() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert thought_record.__version__ in result.output


def test_stub_modules_importable() -> None:
    for module in ("flow", "prompts", "storage", "models"):
        assert import_module(f"thought_record.{module}") is not None


def test_console_script_version() -> None:
    exe = shutil.which("thought-record")
    if exe is None:
        pytest.skip("thought-record console script not on PATH")
    result = subprocess.run([exe, "--version"], capture_output=True, text=True)
    assert result.returncode == 0
    assert thought_record.__version__ in result.stdout


def test_list_newest_first_and_exact_line_format(entries) -> None:
    create_entry("Old", _sections(), now=datetime(2026, 7, 14, 10, 0, 0))
    create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    result = runner.invoke(app, ["list"])
    assert result.exit_code == 0
    lines = result.output.splitlines()
    assert lines == [
        "2026-07-14-143022  2026-07-14 14:30  My evening",
        "2026-07-14-100000  2026-07-14 10:00  Old",
    ]


def test_list_default_limit_20_and_limit_zero_is_all(entries) -> None:
    for i in range(25):
        create_entry(f"Entry {i:02d}", _sections(), now=datetime(2026, 7, 14, 10, i, 0))
    result = runner.invoke(app, ["list"])
    assert result.exit_code == 0
    assert len(result.output.splitlines()) == 20
    result = runner.invoke(app, ["list", "--limit", "0"])
    assert result.exit_code == 0
    assert len(result.output.splitlines()) == 25
    result = runner.invoke(app, ["list", "--limit", "3"])
    assert result.exit_code == 0
    assert len(result.output.splitlines()) == 3


def test_show_full_id_and_unique_prefix(entries) -> None:
    entry = create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    for query in (entry.id, "20260714-1430"):
        result = runner.invoke(app, ["show", query])
        assert result.exit_code == 0
        assert result.output == (entries / f"{entry.id}-my-evening.md").read_text(encoding="utf-8")


def test_show_not_found_exits_1(entries) -> None:
    create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    result = runner.invoke(app, ["show", "19990101-000000"])
    assert result.exit_code == 1
    assert "no entry" in result.output.lower()


def test_show_ambiguous_exits_1(entries) -> None:
    now = datetime(2026, 7, 14, 14, 30, 22)
    create_entry("One", _sections(), now=now)
    create_entry("Two", _sections(), now=now)
    result = runner.invoke(app, ["show", "20260714-143022"])
    assert result.exit_code == 1
    assert "ambiguous" in result.output.lower()


def test_search_match_output_format(entries) -> None:
    create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    result = runner.invoke(app, ["search", "BORING"])
    assert result.exit_code == 0
    lines = result.output.splitlines()
    assert lines == [
        "2026-07-14-143022  My evening  Everyone thinks I'm boring.",
        "2026-07-14-143022  My evening  I was quiet, not boring.",
    ]


def test_search_no_match_exits_1(entries) -> None:
    create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    result = runner.invoke(app, ["search", "no-such-term"])
    assert result.exit_code == 1


def test_missing_argument_is_usage_error_exit_2(entries) -> None:
    result = runner.invoke(app, ["show"])
    assert result.exit_code == 2
