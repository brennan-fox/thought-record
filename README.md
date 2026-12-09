# thought-record

Your assistant to navigate emotions and create meaningful thought records. Based on cognitive behavioural therapy (CBT) cognitive restructuring practice.

Fully offline and local-first: entries are plain Markdown files on your own disk.

## Install

Requires Python ≥ 3.11.

```sh
pipx install .
# or
uv tool install .
```

## Usage

```console
$ thought-record --version
0.1.0
```

### Commands

| Command | Description |
|---|---|
| `thought-record new --full [TITLE]` | Create a new entry: assembles the empty template and opens it in your editor. Prompts for the title when omitted. |
| `thought-record list [--limit N]` | List entries, newest first (default limit 20; `0` = all). |
| `thought-record show <id>` | Print the raw Markdown of an entry. `<id>` is a full ID or a unique prefix. |
| `thought-record search <term>` | Case-insensitive search over titles and bodies; prints id, title, and matching line per hit. Exits `1` when nothing matches. |
| `thought-record edit <id>` | Open an existing entry in your editor; changes persist on editor exit. |
| `thought-record --version` | Print the version and exit. |

### Examples

```console
$ thought-record new --full "My evening"
# opens the editor with the empty thought-record template; save to write the entry

$ thought-record list
2026-12-09-143022  2026-12-09 14:30  My evening

$ thought-record show 2026-12-09-143022
# prints the raw Markdown file

$ thought-record show 20261209-1430   # unique prefixes work too

$ thought-record search anxious
2026-12-09-143022  My evening  I felt anxious about the presentation

$ thought-record edit 2026-12-09-143022
# reopens the entry in the editor
```

## Configuration

Entries are stored as `{id}-{slug}.md` files (YAML frontmatter + Markdown sections) in:

- `$THOUGHT_RECORD_DIR` when set, otherwise `~/.thought-record/entries/` (created on first write).

The editor used by `new --full` and `edit` is resolved as:

1. `$EDITOR` when set;
2. `nano` when found on `PATH`;
3. otherwise an error on stderr and exit code `1`.

## Development

```sh
uv sync --all-groups   # install dev dependencies
uv run ruff format     # format
uv run ruff check      # lint
uv run pytest          # test
```

## Specification

See [SPEC.md](SPEC.md) for the full design: storage format, command semantics, exit codes, flow schema, and milestones.
