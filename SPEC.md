Here is the re-drafted specification with the project renamed to **`thought-record`** throughout.

---

# Specification: `thought-record` — a CLI thought-record journal

**Version:** 0.2 (spec) · **Status:** draft for review · **Date:** 2026-07-14
**Changes from v0.1 of this spec:** project renamed `journal` → `thought-record`; all commands, package name, paths, and env vars updated accordingly. No behavioral changes.

## 1. Goals and non-goals

**Goals**
- A personal CLI journal for CBT-style thought records, usable daily with minimal cognitive load.
- Progressive, one-question-at-a-time entry creation.
- Friendly editing (nano-like; no vi/emacs knowledge required).
- Fully offline and local-first; LLM integration is optional and deferred.
- A real, maintainable project: tests, CI, versioning, changelog from day one.

**Non-goals for v0.1**
- No LLM calls (phase 3, designed for but not implemented).
- No `delete`, no tag editing, no drafts/resume (`thought-record continue`), no cloud sync, no encryption, no multi-user anything.
- No embedded full-screen editor (textual-based nano clone) — rejected as too much for phase 1.

## 2. Tech stack

| Concern | Choice |
|---|---|
| Language | Python ≥ 3.11 (stdlib `tomllib`) |
| Project/env mgmt | `uv`, `src/` layout |
| CLI framework | `typer` (console script `thought-record = "thought_record.cli:app"`) |
| Interactive prompts | `questionary` (built on `prompt_toolkit`; gives line editing + answer history) |
| Output | `rich` |
| Config/flow files | TOML |
| Tests | `pytest` |
| Lint/format | `ruff` |
| CI | GitHub Actions: ruff + pytest, Python 3.11 & 3.12 |
| Install for users | `pipx install .` / `uv tool install .` |

## 3. Repository structure

```
thought-record/
├── pyproject.toml
├── README.md
├── CHANGELOG.md                 # Keep a Changelog format
├── SPEC.md                      # this document
├── .gitignore
├── .github/workflows/ci.yml
├── src/thought_record/
│   ├── __init__.py              # __version__ (single source of truth)
│   ├── cli.py                   # typer app; thin — parses args, calls core
│   ├── flow.py                  # flow loader + runner (pure; IO injected)
│   ├── prompts.py               # questionary wrapper, history, editor launch
│   ├── storage.py               # entry CRUD on disk, ID resolution, search
│   ├── models.py                # Entry dataclass, frontmatter, assembly
│   ├── llm.py                   # phase 3 only; behind suggest() interface
│   └── flows/
│       └── thought_record.toml  # default flow
└── tests/
    ├── test_flow.py
    ├── test_storage.py
    └── test_cli.py
```

## 4. Storage format

- **Directory:** default `~/.thought-record/entries/`; overridden by env var `THOUGHT_RECORD_DIR`. Created on first write. User config at `~/.thought-record/config.toml`; user flows at `~/.thought-record/flows/*.toml`.
- **File name:** `{id}-{slug}.md` where `id = YYYYMMDD-HHMMSS` (local time) and `slug` is the title lowercased, non-alphanumerics → `-`, max 40 chars. On same-second collision, append `-2`, `-3`, …
- **File content:** Markdown with frontmatter:

```markdown
---
id: 2026-07-14-143022
title: My evening
created: 2026-07-14T14:30:22
updated: 2026-07-14T14:30:22
tags: []
flow: thought_record
---

## Situation
…

## Automatic thoughts
…

## Emotions (0-100)
…

## Evidence for
…

## Evidence against
…

## Balanced thought
…
```

- Plain files are the source of truth: entries remain readable/editable without the tool.

## 5. Command interface

Exit codes: `0` success · `1` not-found / no-results / editor-missing (message on stderr) · `2` usage error (typer default) · `130` user abort (Ctrl-C), nothing written.

| Command | Behavior |
|---|---|
| `thought-record new [TITLE] [--flow NAME]` | Interactive Q&A flow (default `thought_record`). If `TITLE` omitted, first prompt is "Title for this entry:". Ends with review + save prompt (see §6) |
| `thought-record new --full [TITLE]` | Assemble empty template and open it in the editor; save on editor exit |
| `thought-record list [--limit N]` | Newest first, default limit 20 (`0` = all). Line format: `2026-07-14-143022  2026-07-14 14:30  My evening` |
| `thought-record show <id>` | `<id>` = full ID or unique prefix. Prints raw file. Exit `1` if not found or ambiguous |
| `thought-record search <term>` | Case-insensitive substring over title + body; prints matching entries (id, title, matching line). Exit `1` when no matches (grep-like) |
| `thought-record edit <id>` | Open entry in editor (§7) |
| `thought-record --version` | Prints `__version__` |

## 6. Interactive flow (progressive prompting)

**Flow file schema** (TOML, ordered `[[section]]` array):

| Field | Required | Default | Notes |
|---|---|---|---|
| `key` | yes | — | unique, snake_case; maps to template heading |
| `question` | yes | — | the prompt shown to the user |
| `hint` | no | none | smaller helper text under the question |
| `multiline` | no | `false` | multi-line answer; ends on a line containing only `.` |
| `llm_hint` | no | `false` | phase 3 only; ignored in v0.1–v0.2 |
| `llm_suggest` | no | `false` | phase 3 only; ignored in v0.1–v0.2 |

**Runner semantics** (`flow.py`, pure — receives `ask(question, hint, multiline) -> str` and `print`):
1. For each section in order: show question (+hint), collect answer.
2. Empty answer → section left blank, flow continues.
3. Ctrl-C → abort, exit `130`, **nothing is written** (decided: no drafts in v0.1).
4. After the last section, assemble the Markdown entry and display it.
5. Prompt `Save this entry? [Y/n/e]`: `y` save · `n` discard, exit `0` · `e` open the assembled text in the editor, then ask again.
6. On save: write file, print path and ID, exit `0`.

**Testability:** the runner never imports the prompter; tests inject a fake `ask` returning canned answers and assert the assembled Markdown.

## 7. Editor integration (nano-like)

Resolution order for the editor used by `edit`, `--full`, and `e` at review:
1. `$EDITOR` if set;
2. `nano` if found on `PATH` (`shutil.which`);
3. otherwise: error on stderr ("set $EDITOR or install nano"), exit `1`.

Rationale: real nano shows its own keybindings (`^O` save, `^X` exit), so no vi/emacs knowledge is needed; power users keep their editor via `$EDITOR`. Known limitation: nano is not standard on Windows — noted, not solved in v0.1.

## 8. LLM integration (phase 3 — designed, not built)

- **Config** in `~/.thought-record/config.toml`: `[llm] enabled = false` (default; fully offline), `provider`, `model`. API key via env `THOUGHT_RECORD_LLM_API_KEY`, never stored in a file.
- **Seam:** `flow.py` keeps its injected `ask()`; the LLM wraps it in `prompts.py`. `llm.py` exposes `suggest(section, previous_answers) -> str`. Flow files and storage format are unchanged; only the optional TOML keys (`llm_hint`, `llm_suggest`) activate behavior.
- **Three touchpoints:** dynamic hints from prior answers; question rephrasing on demand; post-answer suggestion. **Rule: LLM text is never auto-saved** — user chooses keep / use suggestion / edit.
- **Extra command (phase 3):** `thought-record reflect <id>` — suggest a balanced thought for a saved entry.

## 9. Testing

- `tests/test_flow.py`: canned-answer fake → correct section mapping, skip-on-empty, abort writes nothing, review prompt.
- `tests/test_storage.py`: file naming/slug/collision, ID prefix resolution (unique vs ambiguous), search case-insensitivity, frontmatter round-trip.
- `tests/test_cli.py`: via `CliRunner` with prompts monkeypatched — `new`, `list` ordering, `show` exit codes, `search` no-match exit `1`, `--version`.
- LLM code (phase 3) is tested with mocks only; no real API calls in tests.

## 10. Versioning, releases, maintenance

- Semantic versioning; `__version__` in `src/thought_record/__init__.py` is the single source (`pyproject.toml` reads it dynamically).
- `CHANGELOG.md` in Keep a Changelog format; every release adds an entry.
- Release = bump version + changelog + `git tag vX.Y.Z`; GitHub Releases later.
- Issues for every idea/bug (even solo); PRs for changes; CI must be green before merge.

## 11. Milestones

1. **v0.1** — repo scaffold, storage, `new --full`, `list`, `show`, `search`, `edit`, tests, CI, README, first tag. (~a weekend)
2. **v0.2** — interactive Q&A flow (`new` without `--full`), flow TOML, review prompt.
3. **v0.3** — polish: answer history, `thought-record continue <id>` for blank sections.
4. **v1.0** — optional LLM layer per §8, `reflect` command.

## 12. Decisions log & open questions

Decided: abort discards (no drafts in v0.1) · search exits `1` on no match · ID prefix matching · nano as default editor · flow-as-TOML · LLM optional/off by default, never auto-saved.

Open for your review:
1. Should `thought-record new` without `TITLE` prompt for the title first (as specced), or require it as an argument?
2. `list` default limit 20 — fine, or prefer all-by-default?
3. Should `show` print the raw Markdown file (specced) or a rendered view?

---

That's the full spec with the rename applied. Once you approve it, give me the GitHub repo (e.g. `yourname/thought-record` — create it on GitHub first if needed) and I'll scaffold the project and open a PR with `SPEC.md` and the v0.1 code.