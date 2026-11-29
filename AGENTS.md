# AGENTS.md — thought-record

This file is the single source of agent instructions for this repository. It is read natively by Mistral Vibe and OpenCode. Do not create other agent-config files (no `CLAUDE.md`, no `.cursor/rules`, etc.) for this repo.

The first four sections are Andrej Karpathy's four principles for LLM coding agents (from `forrestchang/andrej-karpathy-skills`, MIT). They stay generic. The final section adds project-specific rules from `SPEC.md` — merge, don't replace.

---

## 1. Think Before Coding

Don't assume. Don't hide confusion. State assumptions explicitly, present multiple interpretations instead of picking silently, push back when a simpler approach exists, stop and name what's unclear.

- If the task is ambiguous, say what's ambiguous and what you're assuming before proceeding.
- If you're unsure about a requirement, surface it rather than guessing.
- If a simpler solution exists than the one you're about to implement, say so.

## 2. Simplicity First

Minimum code that solves the problem. No unrequested features, no single-use abstractions, no speculative configurability, no error handling for impossible scenarios.

- Test: would a senior engineer call this overcomplicated?
- Prefer deleting code over adding it.
- No "just in case" code paths.

## 3. Surgical Changes

Touch only what you must. Don't improve adjacent code or refactor what isn't broken. Match existing style. Every changed line must trace to the request. Remove only orphans your own edit created.

- If a file or function is unrelated to the task, leave it alone.
- Match the existing patterns, naming, and structure of the code you're editing.

## 4. Goal-Driven Execution

Convert imperative tasks into verifiable goals ("write a test that reproduces the bug, then make it pass"). State a brief plan with a verify step per step for multi-step work.

- For multi-step work: state the plan up front, with how you'll verify each step.
- Prefer "make the test pass" over "implement the feature" framing.

> **Tradeoff note (from upstream):** These guidelines bias toward caution over speed. Use judgment on trivial changes.

---

## Project-specific guidelines (thought-record)

These rules come from `SPEC.md` and apply on top of the four principles above.

### Stack and layout

- Python ≥ 3.11 (stdlib `tomllib`), `src/` layout, managed with `uv`.
- CLI framework: `typer` (console script `thought-record = "thought_record.cli:app"`).
- Interactive prompts: `questionary`; output: `rich`; config/flow files: TOML.
- `cli.py` is thin — it parses args and calls core logic. Keep it that way.
- `flow.py` is a pure runner: it receives `ask(question, hint, multiline) -> str` and `print` as injected dependencies. It must never import the prompter directly.

### Exit codes (SPEC.md §5)

- `0` success · `1` not-found / no-results / editor-missing (message on stderr) · `2` usage error (typer default) · `130` user abort (Ctrl-C), nothing written.

### Testing (SPEC.md §9)

- Tests use `pytest`. Every feature gets tests per §9:
  - `tests/test_flow.py` — canned-answer fake `ask`, assert assembled Markdown.
  - `tests/test_storage.py` — file naming/slug/collision, ID prefix resolution, search, frontmatter round-trip.
  - `tests/test_cli.py` — `CliRunner` with monkeypatched prompts.
- No real LLM API calls in tests (phase 3 code is tested with mocks only).

### Lint, format, CI

- Lint/format with `ruff` (`ruff format` + `ruff check`). CI runs ruff + pytest on Python 3.11 & 3.12 and must be green before merge.

### Minimal diffs

- Every changed line must trace to the request. No drive-by refactors, no unrequested features.

### Versioning and changelog (SPEC.md §10)

- Semantic versioning; `__version__` in `src/thought_record/__init__.py` is the single source of truth.
- `CHANGELOG.md` in Keep a Changelog format; every release adds an entry.
- Issues for every idea/bug; PRs for changes; CI green before merge.

### LLM integration (SPEC.md §8)

- LLM is optional and off by default. **LLM text is never auto-saved** — the user chooses keep / use suggestion / edit.
