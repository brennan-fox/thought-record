"""LLM layer tests (SPEC.md §8, §9; issue #15) — mocks only, no real API calls."""

import json
import urllib.request
from datetime import datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from thought_record import config, flow, llm, prompts
from thought_record.cli import app
from thought_record.flow import resolve_flow, run_flow
from thought_record.models import Entry

runner = CliRunner()

# The packaged default flow marks this section with llm_suggest = true.
BALANCED_QUESTION = "Given all of the above, what would a more balanced thought be?"


@pytest.fixture(autouse=True)
def _clear_llm_state():
    prompts._previous_answers.clear()
    prompts._llm_section.cache_clear()
    config.load_llm_config.cache_clear()
    yield
    prompts._previous_answers.clear()
    prompts._llm_section.cache_clear()
    config.load_llm_config.cache_clear()


@pytest.fixture
def root(tmp_path, monkeypatch) -> Path:
    """Isolated thought-record root; the LLM API key is absent unless a test sets it."""
    dir_ = tmp_path / "root"
    monkeypatch.setenv("THOUGHT_RECORD_DIR", str(dir_))
    monkeypatch.delenv(llm.ENV_API_KEY, raising=False)
    # Keep flow resolution hermetic: user flows live under the isolated root.
    monkeypatch.setattr(flow, "user_flows_dir", lambda: dir_ / "flows")
    return dir_


def _write_config(root: Path, body: str) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    path = root / "config.toml"
    path.write_text(body, encoding="utf-8")
    return path


def _enable_llm(root: Path, provider: str = "mock", model: str = "mock-model") -> None:
    _write_config(root, f'[llm]\nenabled = true\nprovider = "{provider}"\nmodel = "{model}"\n')


class _RecordingProvider:
    """Fake provider: records calls, returns a canned reply (no network)."""

    def __init__(self, reply: str = "LLM reply") -> None:
        self.reply = reply
        self.calls: list[dict] = []

    def __call__(self, prompt: str, *, model: str, api_key: str) -> str:
        self.calls.append({"prompt": prompt, "model": model, "api_key": api_key})
        return self.reply


@pytest.fixture
def mock_provider(monkeypatch) -> _RecordingProvider:
    provider = _RecordingProvider()
    monkeypatch.setitem(llm.PROVIDERS, "mock", provider)
    return provider


def _patch_text(monkeypatch, answers: list[str | None]) -> list[tuple[str, dict]]:
    """Fake questionary.text yielding canned answers; returns recorded (message, kwargs)."""
    calls: list[tuple[str, dict]] = []
    it = iter(answers)

    class _Q:
        def __init__(self, answer):
            self._answer = answer

        def ask(self):
            return self._answer

    def fake_text(message: str, **kwargs) -> _Q:
        calls.append((message, kwargs))
        return _Q(next(it))

    monkeypatch.setattr(prompts.questionary, "text", fake_text)
    return calls


def _patch_select(monkeypatch, choice: str | None) -> None:
    class _S:
        def ask(self):
            return choice

    monkeypatch.setattr(prompts.questionary, "select", lambda *a, **k: _S())


def _user_flow(root: Path, body: str) -> None:
    """Write a user flow under the isolated root (root fixture patches user_flows_dir)."""
    flows = root / "flows"
    flows.mkdir(parents=True, exist_ok=True)
    (flows / "mini.toml").write_text(body, encoding="utf-8")


# ---------------------------------------------------------------------------
# Config parsing (issue #15): default disabled; enabled with provider/model
# ---------------------------------------------------------------------------


def test_config_missing_file_defaults_to_disabled(root) -> None:
    assert config.load_llm_config() == config.LLMConfig(enabled=False, provider=None, model=None)
    assert llm.is_enabled() is False


def test_config_without_llm_section_defaults_to_disabled(root) -> None:
    _write_config(root, "[other]\nkey = 1\n")
    assert config.load_llm_config().enabled is False


def test_config_explicitly_disabled(root) -> None:
    _write_config(root, '[llm]\nenabled = false\nprovider = "openai"\n')
    cfg = config.load_llm_config()
    assert cfg.enabled is False
    assert cfg.provider == "openai"


def test_config_enabled_with_provider_and_model(root) -> None:
    _write_config(root, '[llm]\nenabled = true\nprovider = "openai"\nmodel = "gpt-x"\n')
    cfg = config.load_llm_config()
    assert cfg == config.LLMConfig(enabled=True, provider="openai", model="gpt-x")
    assert llm.is_enabled() is True


def test_config_invalid_toml_raises(root) -> None:
    _write_config(root, "this is not = = valid toml {{{")
    with pytest.raises(config.ConfigError, match="invalid TOML"):
        config.load_llm_config()


def test_config_non_bool_enabled_raises(root) -> None:
    _write_config(root, '[llm]\nenabled = "yes"\n')
    with pytest.raises(config.ConfigError, match="enabled must be a boolean"):
        config.load_llm_config()


def test_config_path_respects_env_dir_and_home_default(root, monkeypatch, tmp_path) -> None:
    assert config.config_path() == root / "config.toml"
    monkeypatch.delenv("THOUGHT_RECORD_DIR")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert config.config_path() == tmp_path / ".thought-record" / "config.toml"


def test_reset_llm_state_clears_answers_and_section_cache(root, mock_provider, monkeypatch) -> None:
    """reset_llm_state() clears _previous_answers and the _llm_section lru_cache."""
    _enable_llm(root)
    monkeypatch.setenv(llm.ENV_API_KEY, "sk-test-key")
    _patch_text(monkeypatch, ["an answer"])
    _patch_select(monkeypatch, "keep")
    prompts.ask(BALANCED_QUESTION, None, False)
    assert prompts._previous_answers, "expected answers populated after ask()"
    assert prompts._llm_section.cache_info().currsize > 0
    prompts.reset_llm_state()
    assert prompts._previous_answers == {}
    assert prompts._llm_section.cache_info().currsize == 0


# ---------------------------------------------------------------------------
# Gating: suggest() only runs when enabled AND the env key is present (§8, §9)
# ---------------------------------------------------------------------------


def test_suggest_disabled_is_noop_and_never_calls_provider(root, mock_provider) -> None:
    assert llm.suggest("balanced_thought", {"situation": "At the store."}) is None
    assert llm.dynamic_hint("situation", {}) is None
    assert llm.rephrase("Q?", {}) is None
    assert mock_provider.calls == []


def test_suggest_enabled_without_api_key_is_noop(root, mock_provider) -> None:
    _enable_llm(root)
    assert llm.suggest("balanced_thought", {}) is None
    assert mock_provider.calls == []


def test_suggest_enabled_with_key_calls_provider(root, mock_provider, monkeypatch) -> None:
    _enable_llm(root, provider="mock", model="mock-model")
    monkeypatch.setenv(llm.ENV_API_KEY, "sk-test-key")
    result = llm.suggest("balanced_thought", {"situation": "At the store."})
    assert result == "LLM reply"
    assert len(mock_provider.calls) == 1
    call = mock_provider.calls[0]
    assert call["api_key"] == "sk-test-key"  # key passed to provider, never stored
    assert call["model"] == "mock-model"
    assert "balanced_thought" in call["prompt"]
    assert "At the store." in call["prompt"]


def test_suggest_unknown_provider_raises(root, monkeypatch) -> None:
    _enable_llm(root, provider="no_such_provider")
    monkeypatch.setenv(llm.ENV_API_KEY, "sk-test-key")
    with pytest.raises(llm.LLMError, match="unknown llm provider"):
        llm.suggest("situation", {})


def test_openai_provider_posts_bearer_key_and_returns_content(monkeypatch) -> None:
    """The built-in provider sends the env key as a Bearer header (urlopen mocked)."""
    captured: dict = {}

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self) -> bytes:
            return json.dumps(
                {"choices": [{"message": {"content": "  suggested text  "}}]}
            ).encode()

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["headers"] = dict(request.header_items())
        captured["body"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return _Resp()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    out = llm._openai_chat("prompt text", model="m", api_key="sk-abc")
    assert out == "suggested text"
    assert captured["url"] == "https://api.openai.com/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer sk-abc"
    assert captured["body"]["model"] == "m"
    assert captured["body"]["messages"][-1] == {"role": "user", "content": "prompt text"}


def test_no_network_when_disabled(root, monkeypatch) -> None:
    """Disabled (default) → no LLM code path executes; urlopen would blow up if called."""

    def forbidden(*args, **kwargs):
        raise AssertionError("network call while LLM disabled")

    monkeypatch.setattr(urllib.request, "urlopen", forbidden)
    _patch_text(monkeypatch, ["my answer"])
    assert prompts.ask(BALANCED_QUESTION, None, False) == "my answer"


# ---------------------------------------------------------------------------
# Touchpoints through the ask() wrapper (flow.py seam unchanged)
# ---------------------------------------------------------------------------


def test_llm_suggest_flag_offers_suggestion_and_use_saves_it(
    root, mock_provider, monkeypatch
) -> None:
    _enable_llm(root)
    monkeypatch.setenv(llm.ENV_API_KEY, "sk-test-key")
    _patch_text(monkeypatch, ["my own answer"])
    _patch_select(monkeypatch, "use")
    answer = prompts.ask(BALANCED_QUESTION, None, False)
    assert answer == "LLM reply"  # user chose "use suggestion"
    assert mock_provider.calls[0]["api_key"] == "sk-test-key"


def test_llm_suggest_flag_keep_saves_original_and_never_autosaves_llm_text(
    root, mock_provider, monkeypatch
) -> None:
    _enable_llm(root)
    monkeypatch.setenv(llm.ENV_API_KEY, "sk-test-key")
    _patch_text(monkeypatch, ["my own answer"])
    _patch_select(monkeypatch, "keep")
    answer = prompts.ask(BALANCED_QUESTION, None, False)
    assert answer == "my own answer"
    assert mock_provider.calls, "suggestion was still generated, just not auto-saved"


def test_llm_suggest_flag_edit_returns_user_edited_text(root, mock_provider, monkeypatch) -> None:
    _enable_llm(root)
    monkeypatch.setenv(llm.ENV_API_KEY, "sk-test-key")
    _patch_text(monkeypatch, ["my own answer", "user-edited text"])
    _patch_select(monkeypatch, "edit")
    answer = prompts.ask(BALANCED_QUESTION, None, False)
    assert answer == "user-edited text"


def test_llm_keys_ignored_when_disabled(root, mock_provider, monkeypatch) -> None:
    """Packaged flow has llm_suggest = true, but disabled config → touchpoint inert."""
    _patch_text(monkeypatch, ["plain answer"])
    _patch_select(
        monkeypatch, None
    )  # select must never be reached; None would raise KeyboardInterrupt
    answer = prompts.ask(BALANCED_QUESTION, None, False)
    assert answer == "plain answer"
    assert mock_provider.calls == []


def test_llm_hint_flag_appends_dynamic_hint(root, mock_provider, monkeypatch) -> None:
    _enable_llm(root)
    monkeypatch.setenv(llm.ENV_API_KEY, "sk-test-key")
    _user_flow(
        root,
        '[[section]]\nkey = "situation"\nquestion = "What happened?"\nhint = "Base hint."\n'
        "llm_hint = true\n",
    )
    calls = _patch_text(monkeypatch, ["an answer"])
    prompts.ask("What happened?", "Base hint.", False)
    assert calls[0][1]["instruction"] == "Base hint.\nLLM reply"
    assert mock_provider.calls[0]["prompt"].startswith("Answers so far")


def test_rephrase_trigger_reasks_rephrased_question(root, mock_provider, monkeypatch) -> None:
    _enable_llm(root)
    monkeypatch.setenv(llm.ENV_API_KEY, "sk-test-key")
    calls = _patch_text(monkeypatch, ["/rephrase", "final answer"])
    _patch_select(monkeypatch, "keep")  # balanced_thought has llm_suggest; keep the re-answer
    answer = prompts.ask(BALANCED_QUESTION, None, False)
    assert answer == "final answer"
    # The rephrased question (provider reply) replaced the original for the re-ask.
    assert calls[1][0] == "LLM reply"


def test_rephrase_failure_does_not_leak_trigger_as_answer(root, mock_provider, monkeypatch) -> None:
    """If llm.rephrase() returns None (e.g. key vanished), the literal '/rephrase' must not
    become the saved answer."""
    _enable_llm(root)
    monkeypatch.setenv(llm.ENV_API_KEY, "sk-test-key")
    monkeypatch.setattr(llm, "rephrase", lambda *a, **k: None)
    _patch_text(monkeypatch, ["/rephrase"])
    answer = prompts.ask(BALANCED_QUESTION, None, False)
    assert answer == ""
    assert answer != "/rephrase"


def test_previous_answers_feed_later_suggestions(root, mock_provider, monkeypatch) -> None:
    _enable_llm(root)
    monkeypatch.setenv(llm.ENV_API_KEY, "sk-test-key")
    _user_flow(
        root,
        '[[section]]\nkey = "situation"\nquestion = "What happened?"\n'
        '[[section]]\nkey = "balanced_thought"\nquestion = "Balanced?"\nllm_suggest = true\n',
    )
    _patch_text(monkeypatch, ["At the store.", "my balanced answer"])
    _patch_select(monkeypatch, "keep")
    prompts.ask("What happened?", None, False)
    prompts.ask("Balanced?", None, False)
    suggest_call = mock_provider.calls[-1]
    assert "situation: At the store." in suggest_call["prompt"]


# ---------------------------------------------------------------------------
# End-to-end through run_flow / the CLI: entry holds user-chosen text only,
# and the API key never lands in any file on disk (issue #15 acceptance)
# ---------------------------------------------------------------------------


def _run_flow_with_prompts_ask(answers: list[str], review: str, select_choice: str, monkeypatch):
    flow_obj = resolve_flow("thought_record")  # packaged flow; balanced_thought has llm_suggest
    _patch_text(monkeypatch, answers + [review])
    _patch_select(monkeypatch, select_choice)
    printed: list[str] = []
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
        flow_obj,
        title="T",
        ask=prompts.ask,  # the injected-ask seam, unchanged
        print_fn=printed.append,
        review=lambda _p: review,
        edit_text=lambda t: t,
        save=save,
    )
    return code, saved


FLOW_ANSWERS = [
    "At dinner.",
    ".",
    "Everyone ignores me.",
    ".",
    "Sadness 70",
    "I spoke little.",
    ".",
    "They asked me questions.",
    ".",
    "I was quiet, not boring.",
    ".",
]


def test_run_flow_with_llm_use_suggestion_saves_suggestion(
    root, mock_provider, monkeypatch
) -> None:
    _enable_llm(root)
    monkeypatch.setenv(llm.ENV_API_KEY, "sk-test-key")
    code, saved = _run_flow_with_prompts_ask(FLOW_ANSWERS, "y", "use", monkeypatch)
    assert code == 0
    # The user chose "use suggestion": the saved entry holds the LLM text.
    assert saved[0]["balanced_thought"] == "LLM reply"


def test_run_flow_with_llm_keep_saves_only_user_text(root, mock_provider, monkeypatch) -> None:
    _enable_llm(root)
    monkeypatch.setenv(llm.ENV_API_KEY, "sk-test-key")
    code, saved = _run_flow_with_prompts_ask(FLOW_ANSWERS, "y", "keep", monkeypatch)
    assert code == 0
    assert saved[0]["balanced_thought"] == "I was quiet, not boring."
    assert "LLM reply" not in str(saved[0])


def test_cli_new_with_llm_never_writes_api_key_to_disk(root, mock_provider, monkeypatch) -> None:
    _enable_llm(root)
    monkeypatch.setenv(llm.ENV_API_KEY, "sk-secret-key-123")
    _patch_text(monkeypatch, FLOW_ANSWERS + ["y"])
    _patch_select(monkeypatch, "use")
    result = runner.invoke(app, ["new", "My evening"])
    assert result.exit_code == 0
    files = list(root.rglob("*"))
    assert files, "expected entry + history files under the root"
    for path in files:
        if path.is_file():
            assert "sk-secret-key-123" not in path.read_text(encoding="utf-8"), path
    # And the saved entry contains the user-chosen suggestion, not the key.
    (entry_file,) = root.glob("*.md")
    assert "LLM reply" in entry_file.read_text(encoding="utf-8")


def test_cli_new_with_llm_disabled_runs_fully_offline(root, monkeypatch) -> None:
    """Default config (no [llm]) → no provider, no suggestion prompt, entry saved as typed."""

    def forbidden(*args, **kwargs):
        raise AssertionError("network call while LLM disabled")

    monkeypatch.setattr(urllib.request, "urlopen", forbidden)
    _patch_text(monkeypatch, FLOW_ANSWERS + ["y"])

    def fail_select(*args, **kwargs):
        raise AssertionError("suggestion prompt shown while LLM disabled")

    monkeypatch.setattr(prompts.questionary, "select", fail_select)
    result = runner.invoke(app, ["new", "My evening"])
    assert result.exit_code == 0
    (entry_file,) = root.glob("*.md")
    text = entry_file.read_text(encoding="utf-8")
    assert "I was quiet, not boring." in text
