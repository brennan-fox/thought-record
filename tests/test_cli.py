import re
from importlib import import_module

from typer.testing import CliRunner

import thought_record
from thought_record.cli import app

runner = CliRunner()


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
