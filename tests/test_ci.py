from pathlib import Path

CI_PATH = Path(__file__).parent.parent / ".github" / "workflows" / "ci.yml"


def _ci_content() -> str:
    return CI_PATH.read_text()


def test_ci_workflow_has_python_matrix() -> None:
    content = _ci_content()
    assert 'python-version: ["3.11", "3.12"]' in content
    assert "fail-fast: false" in content


def test_ci_workflow_runs_ruff_and_pytest() -> None:
    content = _ci_content()
    assert "astral-sh/setup-uv" in content
    assert "ruff format --check" in content
    assert "ruff check" in content
    assert "uv run pytest" in content
