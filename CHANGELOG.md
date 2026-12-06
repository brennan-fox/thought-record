# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Project scaffold: `pyproject.toml` with hatchling build backend, `src/` layout, and dynamic version sourced from `src/thought_record/__init__.py`
- Console script `thought-record` backed by a minimal typer app in `src/thought_record/cli.py`
- `--version` flag printing `__version__`
- Stub modules `flow.py`, `prompts.py`, `storage.py`, `models.py` (implemented in later milestones)
- Default flow definition `src/thought_record/flows/thought_record.toml`
- Ruff lint/format config and GitHub Actions CI (ruff + pytest on Python 3.11 & 3.12)
- Smoke test plus scaffold-robustness tests (`tests/test_cli.py`, `tests/test_flow.py`, `tests/test_ci.py`, `tests/test_config.py`)
