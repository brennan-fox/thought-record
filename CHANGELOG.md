# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `thought-record continue <id>`: resolves a full ID or unique prefix, re-asks only the sections left blank in the saved entry (in flow order), pre-fills the answered ones, then shows the assembled entry with the `Save this entry? [Y/n/e]` review prompt; saving bumps `updated` while `created` stays unchanged; no blank sections prints "no blank sections" and exits 0 untouched; not-found/ambiguous IDs exit 1, Ctrl-C exits 130 with the file untouched

## [0.1.0] - 2026-12-09

### Added

- Project scaffold: `pyproject.toml` with hatchling build backend, `src/` layout, and dynamic version sourced from `src/thought_record/__init__.py`
- Console script `thought-record` backed by a minimal typer app in `src/thought_record/cli.py`
- `--version` flag printing `__version__`
- Stub modules `flow.py`, `prompts.py`, `storage.py`, `models.py` (implemented in later milestones)
- Default flow definition `src/thought_record/flows/thought_record.toml`
- Ruff lint/format config and GitHub Actions CI (ruff + pytest on Python 3.11 & 3.12)
- Smoke test plus scaffold-robustness tests (`tests/test_cli.py`, `tests/test_flow.py`, `tests/test_ci.py`, `tests/test_config.py`)
- `uv lock --check` step in CI to catch lockfile drift
- `uv build` step in CI so packaging (wheel + sdist, dynamic version, package data) is verified on every run
- Additional tests: YAML-parsed CI workflow assertions, flow-schema field typing, console-script subprocess check, CHANGELOG Unreleased guard (`tests/test_changelog.py`)
- `thought-record new --full [TITLE]`: assembles the empty SPEC §4 template, opens it in the resolved editor, saves on editor exit; prompts for the title when omitted
- `thought-record edit <id>`: resolves a full ID or unique prefix and opens the entry file in the editor; changes persist on editor exit
- §5/§7 exit codes for the write commands: editor missing → stderr + exit 1, Ctrl-C → exit 130 with nothing written
- `prompts.ask(question, hint, multiline)` questionary wrapper behind the runner's injected `ask`: hint as helper text, multiline answers terminated by a `.`-only line, Ctrl-C propagates as `KeyboardInterrupt`
