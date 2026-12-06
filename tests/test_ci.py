from pathlib import Path

import yaml

CI_PATH = Path(__file__).parent.parent / ".github" / "workflows" / "ci.yml"


def _load_ci() -> dict:
    with CI_PATH.open() as f:
        return yaml.safe_load(f)


def _steps() -> list[dict]:
    return _load_ci()["jobs"]["ruff-and-pytest"]["steps"]


def test_ci_workflow_has_python_matrix() -> None:
    job = _load_ci()["jobs"]["ruff-and-pytest"]
    assert job["strategy"]["fail-fast"] is False
    assert job["strategy"]["matrix"]["python-version"] == ["3.11", "3.12"]


def test_ci_workflow_runs_ruff_and_pytest() -> None:
    uses = [s.get("uses", "") for s in _steps()]
    runs = [s.get("run", "") for s in _steps()]
    assert any(u.startswith("astral-sh/setup-uv") for u in uses)
    assert any("uv lock --check" in r for r in runs)
    assert any("uv build" in r for r in runs)
    assert any("ruff format --check" in r for r in runs)
    assert any("ruff check" in r for r in runs)
    assert any("pytest" in r for r in runs)
