import tomllib
from datetime import datetime
from importlib.resources import files
from pathlib import Path

import pytest
from prompt_toolkit.history import FileHistory

from thought_record import prompts
from thought_record.flow import (
    Flow,
    FlowNotFoundError,
    FlowValidationError,
    Section,
    load_flow,
    resolve_flow,
    run_flow,
)
from thought_record.models import Entry

EXPECTED_SECTION_ORDER = [
    "situation",
    "automatic_thoughts",
    "emotions",
    "evidence_for",
    "evidence_against",
    "balanced_thought",
]


def _default_flow_path() -> Path:
    flow_file = files("thought_record") / "flows" / "thought_record.toml"
    return Path(str(flow_file))


def _load_flow() -> dict:
    flow_file = files("thought_record") / "flows" / "thought_record.toml"
    with flow_file.open("rb") as f:
        return tomllib.load(f)


# ---------------------------------------------------------------------------
# Package data: the default flow ships inside the installed package (issue #10)
# ---------------------------------------------------------------------------


def test_default_flow_is_packaged_and_loads() -> None:
    flow_file = files("thought_record") / "flows" / "thought_record.toml"
    assert flow_file.is_file(), "default flow TOML missing from package resources"
    flow = load_flow(Path(str(flow_file)))
    assert [s.key for s in flow.sections] == EXPECTED_SECTION_ORDER


# ---------------------------------------------------------------------------
# Existing TOML structure tests (kept from scaffold)
# ---------------------------------------------------------------------------


def test_flow_toml_parses_with_expected_sections_in_order() -> None:
    flow = _load_flow()
    sections = flow["section"]
    assert [s["key"] for s in sections] == EXPECTED_SECTION_ORDER


def test_every_section_has_nonempty_key_and_question() -> None:
    for section in _load_flow()["section"]:
        assert section["key"].replace("_", "").isalnum()
        assert isinstance(section["question"], str) and section["question"]


ALLOWED_SECTION_FIELDS = {"key", "question", "hint", "multiline", "llm_hint", "llm_suggest"}


def test_section_keys_are_unique() -> None:
    keys = [s["key"] for s in _load_flow()["section"]]
    assert len(keys) == len(set(keys))


def test_section_fields_are_valid_and_typed() -> None:
    for section in _load_flow()["section"]:
        assert set(section) <= ALLOWED_SECTION_FIELDS
        if "hint" in section:
            assert isinstance(section["hint"], str)
        for field in ("multiline", "llm_hint", "llm_suggest"):
            if field in section:
                assert isinstance(section[field], bool)


# ---------------------------------------------------------------------------
# load_flow() — schema validation
# ---------------------------------------------------------------------------


def test_load_flow_returns_flow_with_sections_in_order() -> None:
    flow = load_flow(_default_flow_path())
    assert flow.name == "thought_record"
    assert [s.key for s in flow.sections] == EXPECTED_SECTION_ORDER
    assert all(isinstance(s, Section) for s in flow.sections)


def test_load_flow_defaults_optional_fields() -> None:
    flow = load_flow(_default_flow_path())
    emotions = next(s for s in flow.sections if s.key == "emotions")
    assert emotions.hint is None
    assert emotions.multiline is False
    assert emotions.llm_hint is False
    assert emotions.llm_suggest is False


def _write_flow(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "bad.toml"
    path.write_text(content, encoding="utf-8")
    return path


def test_load_flow_missing_section_array_raises(tmp_path) -> None:
    path = _write_flow(tmp_path, 'title = "no sections"\n')
    with pytest.raises(FlowValidationError, match="missing or empty 'section' array"):
        load_flow(path)


def test_load_flow_missing_key_raises(tmp_path) -> None:
    path = _write_flow(tmp_path, '[[section]]\nquestion = "What?"\n')
    with pytest.raises(FlowValidationError, match="'key' is required"):
        load_flow(path)


def test_load_flow_missing_question_raises(tmp_path) -> None:
    path = _write_flow(tmp_path, '[[section]]\nkey = "foo"\n')
    with pytest.raises(FlowValidationError, match="'question' is required"):
        load_flow(path)


def test_load_flow_non_snake_case_key_raises(tmp_path) -> None:
    path = _write_flow(tmp_path, '[[section]]\nkey = "BadKey"\nquestion = "Q?"\n')
    with pytest.raises(FlowValidationError, match="snake_case"):
        load_flow(path)


def test_load_flow_duplicate_key_raises(tmp_path) -> None:
    path = _write_flow(
        tmp_path,
        '[[section]]\nkey = "foo"\nquestion = "Q1?"\n[[section]]\nkey = "foo"\nquestion = "Q2?"\n',
    )
    with pytest.raises(FlowValidationError, match="duplicate key"):
        load_flow(path)


def test_load_flow_unknown_field_raises(tmp_path) -> None:
    path = _write_flow(tmp_path, '[[section]]\nkey = "foo"\nquestion = "Q?"\nbogus = true\n')
    with pytest.raises(FlowValidationError, match="unknown field"):
        load_flow(path)


def test_load_flow_wrong_type_multiline_raises(tmp_path) -> None:
    path = _write_flow(tmp_path, '[[section]]\nkey = "foo"\nquestion = "Q?"\nmultiline = "yes"\n')
    with pytest.raises(FlowValidationError, match="'multiline' must be a boolean"):
        load_flow(path)


def test_load_flow_invalid_toml_raises(tmp_path) -> None:
    path = _write_flow(tmp_path, "this is not = = valid toml {{{")
    with pytest.raises(FlowValidationError, match="invalid TOML"):
        load_flow(path)


# ---------------------------------------------------------------------------
# run_flow() — pure runner with injected callables
# ---------------------------------------------------------------------------


def _make_flow() -> Flow:
    return Flow(
        name="thought_record",
        sections=[
            Section(key="situation", question="What happened?", hint="Where?", multiline=True),
            Section(key="emotions", question="How do you feel?"),
            Section(key="balanced_thought", question="Balanced?", multiline=True),
        ],
    )


def _canned_ask(answers: list[str]):
    """Return an ask callable that yields canned answers in order."""
    it = iter(answers)

    def ask(question: str, hint: str | None, multiline: bool) -> str:
        return next(it)

    return ask


def _capture_print() -> tuple[list[str], object]:
    lines: list[str] = []

    def print_fn(text: str) -> None:
        lines.append(text)

    return lines, print_fn


def test_run_flow_maps_sections_into_assembled_markdown() -> None:
    flow = _make_flow()
    ask = _canned_ask(["At the store.", "Anxious 60", "Maybe it's fine."])
    printed, print_fn = _capture_print()
    saved: list[tuple[str, dict[str, str]]] = []

    def save(title: str, sections: dict[str, str]) -> Entry:
        saved.append((title, sections))
        return Entry(
            id="20260714-143022",
            title=title,
            created=datetime(2026, 7, 14, 14, 30, 22),
            updated=datetime(2026, 7, 14, 14, 30, 22),
            sections=sections,
        )

    code = run_flow(
        flow,
        title="Test entry",
        ask=ask,
        print_fn=print_fn,
        review=lambda _prompt: "y",
        edit_text=lambda text: text,
        save=save,
    )
    assert code == 0
    assert len(saved) == 1
    title, sections = saved[0]
    assert title == "Test entry"
    assert sections == {
        "situation": "At the store.",
        "emotions": "Anxious 60",
        "balanced_thought": "Maybe it's fine.",
    }
    # The assembled markdown was displayed via print_fn
    assert any("## Situation" in line for line in printed)
    assert any("## Emotions (0-100)" in line for line in printed)
    assert any("## Balanced thought" in line for line in printed)


def test_run_flow_skip_on_empty_leaves_section_blank_and_continues() -> None:
    flow = _make_flow()
    ask = _canned_ask(["", "Anxious 60", "OK."])
    printed, print_fn = _capture_print()
    saved: list[dict[str, str]] = []

    def save(title: str, sections: dict[str, str]) -> Entry:
        saved.append(sections)
        return Entry(
            id="x",
            title=title,
            created=datetime(2026, 7, 14),
            updated=datetime(2026, 7, 14),
            sections=sections,
        )

    code = run_flow(
        flow,
        title="T",
        ask=ask,
        print_fn=print_fn,
        review=lambda _p: "y",
        edit_text=lambda t: t,
        save=save,
    )
    assert code == 0
    assert saved[0]["situation"] == ""
    assert saved[0]["emotions"] == "Anxious 60"


def test_run_flow_abort_writes_nothing() -> None:
    flow = _make_flow()

    def ask(question: str, hint: str | None, multiline: bool) -> str:
        raise KeyboardInterrupt

    printed, print_fn = _capture_print()
    saved: list[object] = []

    def save(title: str, sections: dict[str, str]) -> Entry:
        saved.append(title)
        raise AssertionError("save should not be called on abort")

    code = run_flow(
        flow,
        title="T",
        ask=ask,
        print_fn=print_fn,
        review=lambda _p: "y",
        edit_text=lambda t: t,
        save=save,
    )
    assert code == 130
    assert saved == []
    assert printed == []


def test_run_flow_review_discard_exits_0_and_saves_nothing() -> None:
    flow = _make_flow()
    ask = _canned_ask(["a", "b", "c"])
    printed, print_fn = _capture_print()
    saved: list[object] = []

    def save(title: str, sections: dict[str, str]) -> Entry:
        saved.append(title)
        raise AssertionError("save should not be called on discard")

    code = run_flow(
        flow,
        title="T",
        ask=ask,
        print_fn=print_fn,
        review=lambda _p: "n",
        edit_text=lambda t: t,
        save=save,
    )
    assert code == 0
    assert saved == []


def test_run_flow_review_edit_then_save() -> None:
    flow = _make_flow()
    ask = _canned_ask(["a", "b", "c"])
    printed, print_fn = _capture_print()
    saved: list[dict[str, str]] = []
    review_answers = iter(["e", "y"])

    def save(title: str, sections: dict[str, str]) -> Entry:
        saved.append(sections)
        return Entry(
            id="edited-id",
            title=title,
            created=datetime(2026, 7, 14),
            updated=datetime(2026, 7, 14),
            sections=sections,
        )

    def edit_text(text: str) -> str:
        # Simulate user editing the balanced_thought section
        return text.replace("## Balanced thought\nc", "## Balanced thought\nedited by user")

    code = run_flow(
        flow,
        title="T",
        ask=ask,
        print_fn=print_fn,
        review=lambda _p: next(review_answers),
        edit_text=edit_text,
        save=save,
    )
    assert code == 0
    assert len(saved) == 1
    assert saved[0]["balanced_thought"] == "edited by user"


def test_run_flow_review_empty_answer_saves() -> None:
    """Empty review answer (just Enter) defaults to save (capital Y in [Y/n/e])."""
    flow = _make_flow()
    ask = _canned_ask(["a", "b", "c"])
    printed, print_fn = _capture_print()
    saved: list[bool] = []

    def save(title: str, sections: dict[str, str]) -> Entry:
        saved.append(True)
        return Entry(
            id="default-save",
            title=title,
            created=datetime(2026, 7, 14),
            updated=datetime(2026, 7, 14),
            sections=sections,
        )

    code = run_flow(
        flow,
        title="T",
        ask=ask,
        print_fn=print_fn,
        review=lambda _p: "",
        edit_text=lambda t: t,
        save=save,
    )
    assert code == 0
    assert saved == [True]


def test_flow_module_has_no_questionary_import() -> None:
    """Purity check: flow.py must not import prompts or questionary (issue #9)."""
    import ast
    import inspect

    import thought_record.flow as flow_module

    tree = ast.parse(inspect.getsource(flow_module))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    assert not any("questionary" in name for name in imported)
    assert not any("prompts" in name for name in imported)


# ---------------------------------------------------------------------------
# prompts.ask() — the questionary-backed prompter (issue #11), questionary mocked
# ---------------------------------------------------------------------------


class _FakeQuestion:
    def __init__(self, answer: str | None) -> None:
        self._answer = answer

    def ask(self) -> str | None:
        return self._answer


def _patch_questionary_text(monkeypatch, answers: list[str | None]) -> list[tuple[str, dict]]:
    """Replace questionary.text with a fake yielding canned answers; return recorded calls."""
    calls: list[tuple[str, dict]] = []
    it = iter(answers)

    def fake_text(message: str, **kwargs) -> _FakeQuestion:
        calls.append((message, kwargs))
        return _FakeQuestion(next(it))

    monkeypatch.setattr(prompts.questionary, "text", fake_text)
    return calls


def test_ask_single_line_passes_question_and_hint(monkeypatch) -> None:
    calls = _patch_questionary_text(monkeypatch, ["At the store."])
    answer = prompts.ask("What happened?", "Where?", multiline=False)
    assert answer == "At the store."
    message, kwargs = calls[0]
    assert message == "What happened?"
    assert kwargs["instruction"] == "Where?"
    assert isinstance(kwargs["history"], FileHistory)


def test_ask_single_line_without_hint_passes_none_instruction(monkeypatch) -> None:
    calls = _patch_questionary_text(monkeypatch, ["Anxious 60"])
    answer = prompts.ask("How do you feel?", None, False)
    assert answer == "Anxious 60"
    message, kwargs = calls[0]
    assert message == "How do you feel?"
    assert kwargs["instruction"] is None
    assert isinstance(kwargs["history"], FileHistory)


def test_ask_allows_empty_answer(monkeypatch) -> None:
    _patch_questionary_text(monkeypatch, [""])
    assert prompts.ask("Anything?", None, False) == ""


def test_ask_multiline_collects_lines_until_dot_only_line(monkeypatch) -> None:
    calls = _patch_questionary_text(monkeypatch, ["first line", "second line", "."])
    answer = prompts.ask("Describe it.", "Be specific.", multiline=True)
    assert answer == "first line\nsecond line"
    assert len(calls) == 3
    assert calls[0][0] == "Describe it."
    assert calls[0][1]["instruction"] == "Be specific."
    # Continuation lines repeat no question and advertise the `.` terminator.
    assert all(message == "" for message, _ in calls[1:])
    assert all(kwargs["instruction"] == prompts._MULTILINE_HINT for _, kwargs in calls[1:])
    # Every prompt session carries the answer history.
    assert all(isinstance(kwargs["history"], FileHistory) for _, kwargs in calls)


def test_ask_multiline_immediate_dot_returns_empty(monkeypatch) -> None:
    _patch_questionary_text(monkeypatch, ["."])
    assert prompts.ask("Describe it.", None, multiline=True) == ""


def test_ask_multiline_dot_with_surrounding_whitespace_terminates(monkeypatch) -> None:
    _patch_questionary_text(monkeypatch, ["line", "  .  "])
    assert prompts.ask("Q?", None, True) == "line"


def test_ask_ctrl_c_raises_keyboard_interrupt(monkeypatch) -> None:
    _patch_questionary_text(monkeypatch, [None])  # questionary returns None on Ctrl-C
    with pytest.raises(KeyboardInterrupt):
        prompts.ask("What happened?", None, False)


def test_ask_multiline_ctrl_c_raises_keyboard_interrupt(monkeypatch) -> None:
    _patch_questionary_text(monkeypatch, ["line one", None])
    with pytest.raises(KeyboardInterrupt):
        prompts.ask("What happened?", None, True)


# ---------------------------------------------------------------------------
# Answer history (issue #13): FileHistory under the thought-record root (§4)
# ---------------------------------------------------------------------------


def test_history_path_respects_thought_record_dir_env(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("THOUGHT_RECORD_DIR", str(tmp_path / "root"))
    assert prompts.history_path() == tmp_path / "root" / "history"


def test_history_path_defaults_under_home_thought_record(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("THOUGHT_RECORD_DIR", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert prompts.history_path() == tmp_path / ".thought-record" / "history"


def test_ask_constructs_prompt_session_with_file_history(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("THOUGHT_RECORD_DIR", str(tmp_path))
    calls = _patch_questionary_text(monkeypatch, ["an answer"])
    prompts.ask("Q?", None, False)
    history = calls[0][1]["history"]
    assert isinstance(history, FileHistory)
    assert Path(history.filename) == tmp_path / "history"


class _PersistingFakeQuestion:
    """Fake question that stores the accepted answer into the history object,
    the way prompt_toolkit's buffer does on accept (append_to_history)."""

    def __init__(self, answer: str | None, history) -> None:
        self._answer = answer
        self._history = history

    def ask(self) -> str | None:
        if self._answer is not None:
            self._history.append_string(self._answer)
        return self._answer


def _patch_questionary_text_persisting(monkeypatch, answers: list[str | None]) -> None:
    it = iter(answers)

    def fake_text(message: str, **kwargs) -> _PersistingFakeQuestion:
        return _PersistingFakeQuestion(next(it), kwargs["history"])

    monkeypatch.setattr(prompts.questionary, "text", fake_text)


def test_ask_appends_answers_to_history_file_under_root(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("THOUGHT_RECORD_DIR", str(tmp_path))
    _patch_questionary_text_persisting(monkeypatch, ["first answer", "second answer"])
    prompts.ask("Q1?", None, False)
    prompts.ask("Q2?", None, False)
    history_file = tmp_path / "history"
    assert history_file.is_file()
    content = history_file.read_text(encoding="utf-8")
    assert "+first answer" in content
    assert "+second answer" in content


def test_history_file_created_lazily_and_missing_file_tolerated(monkeypatch, tmp_path) -> None:
    root = tmp_path / "root"
    monkeypatch.setenv("THOUGHT_RECORD_DIR", str(root))
    history = prompts._answer_history()
    # The root dir exists so the first append can create the file, but the file
    # itself is not created until an answer is stored.
    assert not (root / "history").exists()
    # A missing history file is not an error.
    assert list(history.load_history_strings()) == []
    history.append_string("earlier answer")
    assert (root / "history").is_file()
    # A later prompt session loads prior answers (recallable with arrow-up).
    reloaded = FileHistory(str(root / "history"))
    assert list(reloaded.load_history_strings()) == ["earlier answer"]


# ---------------------------------------------------------------------------
# resolve_flow() — name resolution: user flows dir overrides packaged (issue #12)
# ---------------------------------------------------------------------------


def test_resolve_flow_finds_packaged_default(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr("thought_record.flow.user_flows_dir", lambda: tmp_path / "empty")
    flow = resolve_flow("thought_record")
    assert flow.name == "thought_record"
    assert [s.key for s in flow.sections] == EXPECTED_SECTION_ORDER


def test_resolve_flow_user_flow_overrides_packaged(monkeypatch, tmp_path) -> None:
    user_flows = tmp_path / "flows"
    user_flows.mkdir()
    (user_flows / "thought_record.toml").write_text(
        '[[section]]\nkey = "situation"\nquestion = "Custom question?"\n', encoding="utf-8"
    )
    monkeypatch.setattr("thought_record.flow.user_flows_dir", lambda: user_flows)
    flow = resolve_flow("thought_record")
    assert [s.key for s in flow.sections] == ["situation"]
    assert flow.sections[0].question == "Custom question?"


def test_resolve_flow_unknown_name_raises(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr("thought_record.flow.user_flows_dir", lambda: tmp_path / "empty")
    with pytest.raises(FlowNotFoundError, match="no_such_flow"):
        resolve_flow("no_such_flow")


# ---------------------------------------------------------------------------
# run_flow() with prefilled sections — `continue <id>` subset runner (issue #14)
# ---------------------------------------------------------------------------


def _run_flow_with_prefilled(prefilled: dict[str, str], answers: list[str]):
    """Run the 3-section flow with pre-filled answers; record asked questions."""
    flow = _make_flow()
    asked: list[str] = []
    it = iter(answers)

    def ask(question: str, hint: str | None, multiline: bool) -> str:
        asked.append(question)
        return next(it)

    printed, print_fn = _capture_print()
    saved: list[dict[str, str]] = []

    def save(title: str, sections: dict[str, str]) -> Entry:
        saved.append(sections)
        return Entry(
            id="x",
            title=title,
            created=datetime(2026, 7, 14),
            updated=datetime(2026, 7, 14),
            sections=sections,
        )

    code = run_flow(
        flow,
        title="T",
        ask=ask,
        print_fn=print_fn,
        review=lambda _p: "y",
        edit_text=lambda t: t,
        save=save,
        prefilled=prefilled,
    )
    return code, asked, saved, printed


def test_run_flow_prefilled_keeps_answered_sections_and_asks_only_blanks_in_order() -> None:
    code, asked, saved, _ = _run_flow_with_prefilled(
        {"situation": "At the store.", "emotions": "", "balanced_thought": "Maybe fine."},
        ["Anxious 60"],
    )
    assert code == 0
    # Only the blank emotions section was asked; answered ones were not re-asked.
    assert asked == ["How do you feel?"]
    assert saved[0] == {
        "situation": "At the store.",
        "emotions": "Anxious 60",
        "balanced_thought": "Maybe fine.",
    }


def test_run_flow_prefilled_missing_flow_key_is_asked() -> None:
    code, asked, saved, _ = _run_flow_with_prefilled(
        {"situation": "At the store."}, ["Anxious 60", "Maybe fine."]
    )
    assert code == 0
    assert asked == ["How do you feel?", "Balanced?"]
    assert saved[0]["emotions"] == "Anxious 60"
    assert saved[0]["balanced_thought"] == "Maybe fine."


def test_run_flow_prefilled_whitespace_only_counts_as_blank() -> None:
    code, asked, saved, _ = _run_flow_with_prefilled(
        {"situation": "  \n "}, ["At the store.", "Anxious 60", "OK."]
    )
    assert code == 0
    assert asked == ["What happened?", "How do you feel?", "Balanced?"]
    assert saved[0]["situation"] == "At the store."


def test_run_flow_prefilled_preserves_sections_not_in_flow() -> None:
    code, asked, saved, _ = _run_flow_with_prefilled(
        {"situation": "S", "emotions": "E", "balanced_thought": "B", "extra": "keep me"}, []
    )
    assert code == 0
    assert asked == []
    assert saved[0]["extra"] == "keep me"


def test_run_flow_prefilled_abort_writes_nothing() -> None:
    flow = _make_flow()

    def ask(question: str, hint: str | None, multiline: bool) -> str:
        raise KeyboardInterrupt

    printed, print_fn = _capture_print()
    saved: list[object] = []

    def save(title: str, sections: dict[str, str]) -> Entry:
        saved.append(title)
        raise AssertionError("save should not be called on abort")

    code = run_flow(
        flow,
        title="T",
        ask=ask,
        print_fn=print_fn,
        review=lambda _p: "y",
        edit_text=lambda t: t,
        save=save,
        prefilled={"situation": "already answered"},
    )
    assert code == 130
    assert saved == []
    assert printed == []
