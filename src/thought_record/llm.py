"""Optional LLM layer (SPEC.md §8, phase 3).

Config-gated and off by default: ``[llm] enabled = false`` in
``~/.thought-record/config.toml`` (see config.py) keeps the tool fully offline.
The API key comes only from the ``THOUGHT_RECORD_LLM_API_KEY`` env var and is
never written to any file. LLM text is never auto-saved — prompts.py asks the
user to keep / use suggestion / edit (§8).

The seam is ``suggest(section, previous_answers)``. Providers live in the
``PROVIDERS`` registry; tests replace it with fakes, so no real API calls happen
in the test suite (SPEC.md §9).
"""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Protocol

from thought_record.config import load_llm_config

ENV_API_KEY = "THOUGHT_RECORD_LLM_API_KEY"
DEFAULT_PROVIDER = "openai"
DEFAULT_MODEL = "gpt-4o-mini"
_OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"


class LLMError(Exception):
    """LLM layer misconfiguration (e.g. an unknown provider in config.toml)."""


class Provider(Protocol):
    """A completion provider: prompt -> text. Must not persist the API key."""

    def __call__(self, prompt: str, *, model: str, api_key: str) -> str: ...


def _openai_chat(prompt: str, *, model: str, api_key: str) -> str:
    """Minimal OpenAI-compatible chat completion using only the stdlib."""
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": "You are a concise CBT thought-record assistant."},
                {"role": "user", "content": prompt},
            ],
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        _OPENAI_CHAT_URL,
        data=body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload["choices"][0]["message"]["content"].strip()


# Provider registry — tests monkeypatch this with fakes (no real API calls, §9).
PROVIDERS: dict[str, Provider] = {"openai": _openai_chat}


def is_enabled() -> bool:
    """True only when ``[llm] enabled = true`` in config.toml (default: false, offline)."""
    return load_llm_config().enabled


def _context(previous_answers: dict[str, str]) -> str:
    lines = [f"{key}: {text}" for key, text in previous_answers.items() if text.strip()]
    return "\n".join(lines) if lines else "(nothing answered yet)"


def _call(
    kind: str,
    previous_answers: dict[str, str],
    *,
    section: str = "",
    question: str | None = None,
) -> str | None:
    """Run one LLM touchpoint; returns None (no-op) when disabled or no API key."""
    cfg = load_llm_config()
    if not cfg.enabled:
        return None
    api_key = os.environ.get(ENV_API_KEY)
    if not api_key:
        return None
    provider = PROVIDERS.get(cfg.provider or DEFAULT_PROVIDER)
    if provider is None:
        raise LLMError(f"unknown llm provider {cfg.provider!r} (see [llm] provider in config.toml)")
    if kind == "suggest":
        prompt = (
            f"Answers so far in this thought record:\n{_context(previous_answers)}\n\n"
            f"Suggest a concise '{section}' response. Return only the suggestion text."
        )
    elif kind == "hint":
        prompt = (
            f"Answers so far in this thought record:\n{_context(previous_answers)}\n\n"
            f"Suggest a one-line helper hint for the '{section}' question. Return only the hint."
        )
    else:  # rephrase
        prompt = (
            f"Rephrase this journal question more simply: {question}\n\n"
            f"Answers so far:\n{_context(previous_answers)}\n"
            "Return only the rephrased question."
        )
    return provider(prompt, model=cfg.model or DEFAULT_MODEL, api_key=api_key)


def suggest(section: str, previous_answers: dict[str, str]) -> str | None:
    """Post-answer suggestion for a section (SPEC.md §8 seam).

    Returns None when the LLM layer is disabled or no API key is set.
    """
    return _call("suggest", previous_answers, section=section)


def dynamic_hint(section: str, previous_answers: dict[str, str]) -> str | None:
    """Dynamic hint from prior answers (touchpoint 1, ``llm_hint`` flow key)."""
    return _call("hint", previous_answers, section=section)


def rephrase(question: str, previous_answers: dict[str, str]) -> str | None:
    """Question rephrasing on demand (touchpoint 2)."""
    return _call("rephrase", previous_answers, question=question)
