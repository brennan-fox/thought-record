import tomllib
from pathlib import Path

PYPROJECT_PATH = Path(__file__).parent.parent / "pyproject.toml"


def _load_pyproject() -> dict:
    with PYPROJECT_PATH.open("rb") as f:
        return tomllib.load(f)


def test_console_script() -> None:
    pyproject = _load_pyproject()
    assert pyproject["project"]["scripts"]["thought-record"] == "thought_record.cli:app"


def test_runtime_and_dev_dependencies() -> None:
    pyproject = _load_pyproject()
    runtime = pyproject["project"]["dependencies"]
    dev = pyproject["dependency-groups"]["dev"]
    for pkg in ("typer", "questionary", "rich"):
        assert any(d.startswith(pkg) for d in runtime)
    for pkg in ("pytest", "ruff"):
        assert any(d.startswith(pkg) for d in dev)


def test_ruff_config() -> None:
    ruff = _load_pyproject()["tool"]["ruff"]
    assert ruff["target-version"] == "py311"
    assert {"E", "F", "I", "W"} <= set(ruff["lint"]["select"])


def test_dynamic_version_source() -> None:
    pyproject = _load_pyproject()
    assert "version" in pyproject["project"]["dynamic"]
    assert pyproject["tool"]["hatch"]["version"]["path"] == "src/thought_record/__init__.py"
