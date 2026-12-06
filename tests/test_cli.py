import re
import shutil
import subprocess
from importlib import import_module

import pytest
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


def test_console_script_version() -> None:
    exe = shutil.which("thought-record")
    if exe is None:
        pytest.skip("thought-record console script not on PATH")
    result = subprocess.run([exe, "--version"], capture_output=True, text=True)
    assert result.returncode == 0
    assert thought_record.__version__ in result.stdout
