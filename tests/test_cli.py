import re
import shutil
import subprocess
from datetime import datetime
from importlib import import_module
from pathlib import Path

import pytest
from prompt_toolkit.history import FileHistory
from typer.testing import CliRunner

import thought_record
from thought_record import flow, models, prompts
from thought_record.cli import app
from thought_record.storage import create_entry

runner = CliRunner()


@pytest.fixture
def entries(tmp_path, monkeypatch) -> Path:
    dir_ = tmp_path / "entries"
    monkeypatch.setenv("THOUGHT_RECORD_DIR", str(dir_))
    return dir_


def _sections() -> dict[str, str]:
    return {
        "situation": "At dinner with friends.",
        "automatic_thoughts": "Everyone thinks I'm boring.",
        "emotions": "Sadness 70",
        "evidence_for": "I spoke little.",
        "evidence_against": "They asked me questions.",
        "balanced_thought": "I was quiet, not boring.",
    }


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


def test_list_newest_first_and_exact_line_format(entries) -> None:
    create_entry("Old", _sections(), now=datetime(2026, 7, 14, 10, 0, 0))
    create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    result = runner.invoke(app, ["list"])
    assert result.exit_code == 0
    lines = result.output.splitlines()
    assert lines == [
        "2026-07-14-143022  2026-07-14 14:30  My evening",
        "2026-07-14-100000  2026-07-14 10:00  Old",
    ]


def test_list_default_limit_20_and_limit_zero_is_all(entries) -> None:
    for i in range(25):
        create_entry(f"Entry {i:02d}", _sections(), now=datetime(2026, 7, 14, 10, i, 0))
    result = runner.invoke(app, ["list"])
    assert result.exit_code == 0
    assert len(result.output.splitlines()) == 20
    result = runner.invoke(app, ["list", "--limit", "0"])
    assert result.exit_code == 0
    assert len(result.output.splitlines()) == 25
    result = runner.invoke(app, ["list", "--limit", "3"])
    assert result.exit_code == 0
    assert len(result.output.splitlines()) == 3


def test_show_full_id_and_unique_prefix(entries) -> None:
    entry = create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    for query in (entry.id, "20260714-1430"):
        result = runner.invoke(app, ["show", query])
        assert result.exit_code == 0
        assert result.output == (entries / f"{entry.id}-my-evening.md").read_text(encoding="utf-8")


def test_show_not_found_exits_1(entries) -> None:
    create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    result = runner.invoke(app, ["show", "19990101-000000"])
    assert result.exit_code == 1
    assert "no entry" in result.output.lower()


def test_show_ambiguous_exits_1(entries) -> None:
    now = datetime(2026, 7, 14, 14, 30, 22)
    create_entry("One", _sections(), now=now)
    create_entry("Two", _sections(), now=now)
    result = runner.invoke(app, ["show", "20260714-143022"])
    assert result.exit_code == 1
    assert "ambiguous" in result.output.lower()


def test_search_match_output_format(entries) -> None:
    create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    result = runner.invoke(app, ["search", "BORING"])
    assert result.exit_code == 0
    lines = result.output.splitlines()
    assert lines == [
        "2026-07-14-143022  My evening  Everyone thinks I'm boring.",
        "2026-07-14-143022  My evening  I was quiet, not boring.",
    ]


def test_search_no_match_exits_1(entries) -> None:
    create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    result = runner.invoke(app, ["search", "no-such-term"])
    assert result.exit_code == 1


def test_missing_argument_is_usage_error_exit_2(entries) -> None:
    result = runner.invoke(app, ["show"])
    assert result.exit_code == 2


def _no_nano(monkeypatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)


def test_resolve_editor_prefers_editor_env_over_nano(monkeypatch) -> None:
    monkeypatch.setenv("EDITOR", "vim")
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/nano" if name == "nano" else None)
    assert prompts.resolve_editor() == "vim"


def test_resolve_editor_falls_back_to_nano_on_path(monkeypatch) -> None:
    monkeypatch.delenv("EDITOR", raising=False)
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/nano" if name == "nano" else None)
    assert prompts.resolve_editor() == "/usr/bin/nano"


def test_resolve_editor_empty_editor_env_falls_back_to_nano(monkeypatch) -> None:
    monkeypatch.setenv("EDITOR", "")
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/nano" if name == "nano" else None)
    assert prompts.resolve_editor() == "/usr/bin/nano"


def test_resolve_editor_without_editor_or_nano_raises(monkeypatch) -> None:
    monkeypatch.delenv("EDITOR", raising=False)
    _no_nano(monkeypatch)
    with pytest.raises(prompts.EditorNotFoundError, match=re.escape("set $EDITOR or install nano")):
        prompts.resolve_editor()


def test_launch_editor_without_editor_stderr_and_exit_1(monkeypatch, capsys, tmp_path) -> None:
    monkeypatch.delenv("EDITOR", raising=False)
    _no_nano(monkeypatch)
    target = tmp_path / "entry.md"
    target.write_text("x", encoding="utf-8")
    assert prompts.launch_editor(target) == 1
    assert "set $EDITOR or install nano" in capsys.readouterr().err


def test_launch_editor_spawns_resolved_editor_on_path(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("EDITOR", "myedit")
    calls = []

    def fake_run(cmd):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    target = tmp_path / "entry.md"
    target.write_text("x", encoding="utf-8")
    assert prompts.launch_editor(target) == 0
    assert calls == [["myedit", str(target)]]


def _fake_editor(monkeypatch, behavior) -> None:
    """Replace the editor launch with a fake (issue #7: editor launch monkeypatched)."""
    monkeypatch.setattr(prompts, "launch_editor", behavior)


# ---------------------------------------------------------------------------
# Interactive `new` (issue #12): title prompt, flow runner, review/save prompt
# ---------------------------------------------------------------------------

FLOW_ANSWERS = [
    "At dinner with friends.",
    "Everyone thinks I'm boring.",
    "Sadness 70",
    "I spoke little.",
    "They asked me questions.",
    "I was quiet, not boring.",
]


def _canned_ask(answers: list[str]):
    it = iter(answers)

    def ask(question: str, hint: str | None = None, multiline: bool = False) -> str:
        return next(it)

    return ask


def _stub_flow_prompts(monkeypatch, answers: list[str], reviews: list[str]) -> None:
    monkeypatch.setattr(prompts, "ask", _canned_ask(answers))
    review_it = iter(reviews)
    monkeypatch.setattr(prompts, "review", lambda _prompt: next(review_it))


def test_new_interactive_without_title_prompts_title_first(entries, monkeypatch) -> None:
    asked = []
    monkeypatch.setattr(prompts, "ask_title", lambda: asked.append(True) or "Prompted Title")
    _stub_flow_prompts(monkeypatch, FLOW_ANSWERS, ["y"])
    result = runner.invoke(app, ["new"])
    assert result.exit_code == 0
    assert asked == [True]
    (path,) = entries.glob("*.md")
    assert path.name.endswith("-prompted-title.md")
    assert models.parse(path.read_text(encoding="utf-8")).title == "Prompted Title"


def test_new_interactive_with_title_skips_title_prompt(entries, monkeypatch) -> None:
    def fail_title() -> str:
        raise AssertionError("ask_title must not be called when TITLE is given")

    monkeypatch.setattr(prompts, "ask_title", fail_title)
    _stub_flow_prompts(monkeypatch, FLOW_ANSWERS, ["n"])
    result = runner.invoke(app, ["new", "Given Title"])
    assert result.exit_code == 0


def test_new_interactive_happy_path_displays_assembles_and_saves(entries, monkeypatch) -> None:
    _stub_flow_prompts(monkeypatch, FLOW_ANSWERS, ["y"])
    result = runner.invoke(app, ["new", "My evening"])
    assert result.exit_code == 0
    # Assembled entry is displayed before saving (SPEC.md §6 step 4).
    assert "## Situation" in result.output
    assert "At dinner with friends." in result.output
    files = list(entries.glob("*.md"))
    assert len(files) == 1
    entry = models.parse(files[0].read_text(encoding="utf-8"))
    assert entry.title == "My evening"
    assert entry.flow == "thought_record"
    assert entry.sections["situation"] == "At dinner with friends."
    assert entry.sections["balanced_thought"] == "I was quiet, not boring."
    # Path + ID printed on save, exit 0.
    assert "saved" in result.output
    assert str(files[0]) in result.output
    assert re.sub(r"^(\d{4})(\d{2})(\d{2})-(\d{6})", r"\1-\2-\3-\4", entry.id) in result.output


def test_new_interactive_n_discards_exit_0_and_writes_nothing(entries, monkeypatch) -> None:
    _stub_flow_prompts(monkeypatch, FLOW_ANSWERS, ["n"])
    result = runner.invoke(app, ["new", "My evening"])
    assert result.exit_code == 0
    assert list(entries.glob("*.md")) == []


def test_new_interactive_e_opens_editor_then_reasks_and_saves(entries, monkeypatch) -> None:
    _stub_flow_prompts(monkeypatch, FLOW_ANSWERS, ["e", "y"])
    edits: list[str] = []

    def fake_edit_text(text: str) -> str:
        edits.append(text)
        return text.replace("I was quiet, not boring.", "Edited in review.")

    monkeypatch.setattr(prompts, "edit_text", fake_edit_text)
    result = runner.invoke(app, ["new", "My evening"])
    assert result.exit_code == 0
    assert len(edits) == 1  # editor opened exactly once, then the prompt re-asked
    (path,) = entries.glob("*.md")
    saved = models.parse(path.read_text(encoding="utf-8"))
    assert saved.sections["balanced_thought"] == "Edited in review."


def test_new_interactive_ctrl_c_during_flow_exits_130_no_file(entries, monkeypatch) -> None:
    def abort(question: str, hint: str | None = None, multiline: bool = False) -> str:
        raise KeyboardInterrupt

    monkeypatch.setattr(prompts, "ask", abort)
    result = runner.invoke(app, ["new", "My evening"])
    assert result.exit_code == 130
    assert list(entries.glob("*.md")) == []


def test_new_interactive_ctrl_c_at_title_prompt_exits_130(entries, monkeypatch) -> None:
    def abort() -> str:
        raise KeyboardInterrupt

    monkeypatch.setattr(prompts, "ask_title", abort)
    result = runner.invoke(app, ["new"])
    assert result.exit_code == 130
    assert list(entries.glob("*.md")) == []


def test_new_interactive_ctrl_c_at_review_exits_130_no_file(entries, monkeypatch) -> None:
    monkeypatch.setattr(prompts, "ask", _canned_ask(FLOW_ANSWERS))

    def abort(_prompt: str) -> str:
        raise KeyboardInterrupt

    monkeypatch.setattr(prompts, "review", abort)
    result = runner.invoke(app, ["new", "My evening"])
    assert result.exit_code == 130
    assert list(entries.glob("*.md")) == []


def test_new_interactive_records_answer_history_under_root(entries, monkeypatch) -> None:
    """Answers given in `new` are appended to <root>/history (issue #13)."""
    calls: list[dict] = []
    # Default flow: five multiline sections (answer + "." terminator), one
    # single-line emotions answer, then the review prompt.
    answers = iter(
        [
            "At dinner with friends.",
            ".",
            "Everyone thinks I'm boring.",
            ".",
            "Sadness 70",
            "I spoke little.",
            ".",
            "They asked me questions.",
            ".",
            "I was quiet, not boring.",
            ".",
            "y",
        ]
    )

    def fake_text(message: str, **kwargs):
        calls.append(kwargs)
        answer = next(answers)

        class FakeQuestion:
            def ask(self) -> str:
                # prompt_toolkit persists accepted input via the history object.
                kwargs["history"].append_string(answer)
                return answer

        return FakeQuestion()

    monkeypatch.setattr(prompts.questionary, "text", fake_text)
    result = runner.invoke(app, ["new", "My evening"])
    assert result.exit_code == 0
    # Every prompt session was constructed with a FileHistory under the root.
    assert calls
    assert all(isinstance(kw["history"], FileHistory) for kw in calls)
    assert all(Path(kw["history"].filename) == entries / "history" for kw in calls)
    # The answers given during `new` landed in the history file.
    content = (entries / "history").read_text(encoding="utf-8")
    assert "+At dinner with friends." in content
    assert "+Sadness 70" in content
    assert "+I was quiet, not boring." in content


def test_new_interactive_unknown_flow_name_exits_2_with_error(entries) -> None:
    result = runner.invoke(app, ["new", "My evening", "--flow", "no_such_flow"])
    assert result.exit_code == 2
    assert "no_such_flow" in result.output
    assert list(entries.glob("*.md")) == []


def test_new_interactive_flow_option_selects_user_flow_overriding_packaged(
    entries, monkeypatch, tmp_path
) -> None:
    user_flows = tmp_path / "flows"
    user_flows.mkdir()
    (user_flows / "mini.toml").write_text(
        '[[section]]\nkey = "situation"\nquestion = "What happened?"\n', encoding="utf-8"
    )
    monkeypatch.setattr(flow, "user_flows_dir", lambda: user_flows)
    _stub_flow_prompts(monkeypatch, ["Just this."], ["y"])
    result = runner.invoke(app, ["new", "Mini", "--flow", "mini"])
    assert result.exit_code == 0
    (path,) = entries.glob("*.md")
    entry = models.parse(path.read_text(encoding="utf-8"))
    assert entry.flow == "mini"
    assert entry.sections == {"situation": "Just this."}


def test_new_full_creates_file_with_empty_template(entries, monkeypatch) -> None:
    monkeypatch.setenv("EDITOR", "fake-editor")
    _fake_editor(monkeypatch, lambda path: 0)
    result = runner.invoke(app, ["new", "--full", "My evening"])
    assert result.exit_code == 0
    files = list(entries.glob("*.md"))
    assert len(files) == 1
    assert re.fullmatch(r"\d{8}-\d{6}-my-evening\.md", files[0].name)
    text = files[0].read_text(encoding="utf-8")
    for heading in models.SECTION_HEADINGS.values():
        assert f"## {heading}" in text
    parsed = models.parse(text)
    assert parsed.title == "My evening"
    assert parsed.sections == models.empty_sections()
    assert parsed.flow == "thought_record"
    assert "saved" in result.output


def test_new_full_without_title_prompts_for_title(entries, monkeypatch) -> None:
    monkeypatch.setenv("EDITOR", "fake-editor")
    _fake_editor(monkeypatch, lambda path: 0)
    monkeypatch.setattr(prompts, "ask_title", lambda: "Prompted Title")
    result = runner.invoke(app, ["new", "--full"])
    assert result.exit_code == 0
    (path,) = entries.glob("*.md")
    assert path.name.endswith("-prompted-title.md")
    assert models.parse(path.read_text(encoding="utf-8")).title == "Prompted Title"


def test_new_full_editor_changes_are_saved_on_exit(entries, monkeypatch) -> None:
    monkeypatch.setenv("EDITOR", "fake-editor")

    def fake(path) -> int:
        text = path.read_text(encoding="utf-8")
        path.write_text(text + "\nedited in editor\n", encoding="utf-8")
        return 0

    _fake_editor(monkeypatch, fake)
    result = runner.invoke(app, ["new", "--full", "My evening"])
    assert result.exit_code == 0
    (path,) = entries.glob("*.md")
    assert "edited in editor" in path.read_text(encoding="utf-8")


def test_new_full_missing_editor_exits_1_and_writes_nothing(entries, monkeypatch) -> None:
    def no_editor() -> str:
        raise prompts.EditorNotFoundError("set $EDITOR or install nano")

    monkeypatch.setattr(prompts, "resolve_editor", no_editor)
    result = runner.invoke(app, ["new", "--full", "My evening"])
    assert result.exit_code == 1
    assert "set $EDITOR or install nano" in result.output
    assert list(entries.glob("*.md")) == []


def test_new_full_abort_exits_130_and_writes_nothing(entries, monkeypatch) -> None:
    monkeypatch.setenv("EDITOR", "fake-editor")

    def abort(path) -> int:
        raise KeyboardInterrupt

    _fake_editor(monkeypatch, abort)
    result = runner.invoke(app, ["new", "--full", "My evening"])
    assert result.exit_code == 130
    assert list(entries.glob("*.md")) == []


def test_edit_opens_resolved_file_and_changes_persist(entries, monkeypatch) -> None:
    entry = create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    opened = []

    def fake(path) -> int:
        opened.append(path)
        text = path.read_text(encoding="utf-8")
        path.write_text(text + "\nmore thoughts\n", encoding="utf-8")
        return 0

    _fake_editor(monkeypatch, fake)
    path = entries / f"{entry.id}-my-evening.md"
    for query in (entry.id, "20260714-1430"):
        result = runner.invoke(app, ["edit", query])
        assert result.exit_code == 0
    assert opened == [path, path]
    assert "more thoughts" in path.read_text(encoding="utf-8")


def test_edit_not_found_exits_1(entries) -> None:
    create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    result = runner.invoke(app, ["edit", "19990101-000000"])
    assert result.exit_code == 1
    assert "no entry" in result.output.lower()


def test_edit_ambiguous_exits_1(entries) -> None:
    now = datetime(2026, 7, 14, 14, 30, 22)
    create_entry("One", _sections(), now=now)
    create_entry("Two", _sections(), now=now)
    result = runner.invoke(app, ["edit", "20260714-143022"])
    assert result.exit_code == 1
    assert "ambiguous" in result.output.lower()


def test_edit_missing_editor_exits_1_with_stderr(entries, monkeypatch) -> None:
    entry = create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    monkeypatch.delenv("EDITOR", raising=False)
    _no_nano(monkeypatch)
    result = runner.invoke(app, ["edit", entry.id])
    assert result.exit_code == 1
    assert "set $EDITOR or install nano" in result.output


def test_edit_abort_exits_130_and_leaves_file_unchanged(entries, monkeypatch) -> None:
    entry = create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    monkeypatch.setenv("EDITOR", "fake-editor")

    def abort(path) -> int:
        raise KeyboardInterrupt

    _fake_editor(monkeypatch, abort)
    path = entries / f"{entry.id}-my-evening.md"
    before = path.read_text(encoding="utf-8")
    result = runner.invoke(app, ["edit", entry.id])
    assert result.exit_code == 130
    assert path.read_text(encoding="utf-8") == before


# ---------------------------------------------------------------------------
# `continue <id>` — resume a saved entry, re-ask only blank sections (issue #14)
# ---------------------------------------------------------------------------


def _partial_sections() -> dict[str, str]:
    """An entry with three blank sections (automatic_thoughts, evidence_for, balanced_thought)."""
    return {
        "situation": "At dinner with friends.",
        "automatic_thoughts": "",
        "emotions": "Sadness 70",
        "evidence_for": "",
        "evidence_against": "They asked me questions.",
        "balanced_thought": "",
    }


def _recording_ask(monkeypatch, answers: list[str]) -> list[str]:
    """Canned ask that records each question it was asked; returns the list."""
    asked: list[str] = []
    it = iter(answers)

    def ask(question: str, hint: str | None = None, multiline: bool = False) -> str:
        asked.append(question)
        return next(it)

    monkeypatch.setattr(prompts, "ask", ask)
    return asked


def test_continue_reasks_only_blank_sections_in_flow_order_and_saves(entries, monkeypatch) -> None:
    entry = create_entry("My evening", _partial_sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    asked = _recording_ask(
        monkeypatch, ["Everyone thinks I'm boring.", "I spoke little.", "I was quiet, not boring."]
    )
    monkeypatch.setattr(prompts, "review", lambda _prompt: "y")
    result = runner.invoke(app, ["continue", entry.id])
    assert result.exit_code == 0
    # Only the three blank sections were asked, in flow order.
    assert asked == [
        "What went through your mind at that moment?",
        "What facts or experiences support this thought?",
        "Given all of the above, what would a more balanced thought be?",
    ]
    # Assembled entry shown before the review prompt, then saved.
    assert "## Automatic thoughts" in result.output
    assert "Everyone thinks I'm boring." in result.output
    assert "saved" in result.output
    saved = models.parse((entries / f"{entry.id}-my-evening.md").read_text(encoding="utf-8"))
    assert saved.sections["automatic_thoughts"] == "Everyone thinks I'm boring."
    assert saved.sections["evidence_for"] == "I spoke little."
    assert saved.sections["balanced_thought"] == "I was quiet, not boring."
    # Pre-filled sections were not overwritten.
    assert saved.sections["situation"] == "At dinner with friends."
    assert saved.sections["emotions"] == "Sadness 70"
    assert saved.sections["evidence_against"] == "They asked me questions."


def test_continue_resolves_unique_prefix(entries, monkeypatch) -> None:
    entry = create_entry("My evening", _partial_sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    _recording_ask(monkeypatch, ["a", "b", "c"])
    monkeypatch.setattr(prompts, "review", lambda _prompt: "y")
    result = runner.invoke(app, ["continue", "20260714-1430"])
    assert result.exit_code == 0
    saved = models.parse((entries / f"{entry.id}-my-evening.md").read_text(encoding="utf-8"))
    assert saved.sections["automatic_thoughts"] == "a"
    assert saved.sections["evidence_for"] == "b"
    assert saved.sections["balanced_thought"] == "c"


def test_continue_save_bumps_updated_only_and_created_unchanged(entries, monkeypatch) -> None:
    entry = create_entry("My evening", _partial_sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    _recording_ask(monkeypatch, ["a", "b", "c"])
    monkeypatch.setattr(prompts, "review", lambda _prompt: "y")
    result = runner.invoke(app, ["continue", entry.id])
    assert result.exit_code == 0
    saved = models.parse((entries / f"{entry.id}-my-evening.md").read_text(encoding="utf-8"))
    assert saved.created == datetime(2026, 7, 14, 14, 30, 22)
    assert saved.updated > saved.created


def test_continue_not_found_exits_1(entries) -> None:
    create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    result = runner.invoke(app, ["continue", "19990101-000000"])
    assert result.exit_code == 1
    assert "no entry" in result.output.lower()


def test_continue_ambiguous_exits_1(entries) -> None:
    now = datetime(2026, 7, 14, 14, 30, 22)
    create_entry("One", _sections(), now=now)
    create_entry("Two", _sections(), now=now)
    result = runner.invoke(app, ["continue", "20260714-143022"])
    assert result.exit_code == 1
    assert "ambiguous" in result.output.lower()


def test_continue_no_blank_sections_exits_0_and_leaves_file_untouched(entries, monkeypatch) -> None:
    entry = create_entry("My evening", _sections(), now=datetime(2026, 7, 14, 14, 30, 22))

    def fail_ask(question: str, hint: str | None = None, multiline: bool = False) -> str:
        raise AssertionError("ask must not be called when nothing is blank")

    monkeypatch.setattr(prompts, "ask", fail_ask)
    path = entries / f"{entry.id}-my-evening.md"
    before = path.read_text(encoding="utf-8")
    result = runner.invoke(app, ["continue", entry.id])
    assert result.exit_code == 0
    assert "no blank sections" in result.output
    assert path.read_text(encoding="utf-8") == before


def test_continue_ctrl_c_during_flow_exits_130_and_leaves_file_unchanged(
    entries, monkeypatch
) -> None:
    entry = create_entry("My evening", _partial_sections(), now=datetime(2026, 7, 14, 14, 30, 22))

    def abort(question: str, hint: str | None = None, multiline: bool = False) -> str:
        raise KeyboardInterrupt

    monkeypatch.setattr(prompts, "ask", abort)
    path = entries / f"{entry.id}-my-evening.md"
    before = path.read_text(encoding="utf-8")
    result = runner.invoke(app, ["continue", entry.id])
    assert result.exit_code == 130
    assert path.read_text(encoding="utf-8") == before


def test_continue_ctrl_c_at_review_exits_130_and_leaves_file_unchanged(
    entries, monkeypatch
) -> None:
    entry = create_entry("My evening", _partial_sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    _recording_ask(monkeypatch, ["a", "b", "c"])

    def abort(_prompt: str) -> str:
        raise KeyboardInterrupt

    monkeypatch.setattr(prompts, "review", abort)
    path = entries / f"{entry.id}-my-evening.md"
    before = path.read_text(encoding="utf-8")
    result = runner.invoke(app, ["continue", entry.id])
    assert result.exit_code == 130
    assert path.read_text(encoding="utf-8") == before


def test_continue_n_at_review_discards_exit_0_and_leaves_file_unchanged(
    entries, monkeypatch
) -> None:
    entry = create_entry("My evening", _partial_sections(), now=datetime(2026, 7, 14, 14, 30, 22))
    _recording_ask(monkeypatch, ["a", "b", "c"])
    monkeypatch.setattr(prompts, "review", lambda _prompt: "n")
    path = entries / f"{entry.id}-my-evening.md"
    before = path.read_text(encoding="utf-8")
    result = runner.invoke(app, ["continue", entry.id])
    assert result.exit_code == 0
    assert path.read_text(encoding="utf-8") == before
