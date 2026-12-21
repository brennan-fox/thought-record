"""User config loading (SPEC.md §4, §8): config.toml under the thought-record root."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from thought_record.storage import ENV_DIR


class ConfigError(Exception):
    """Raised when config.toml exists but is invalid."""


def config_path() -> Path:
    """Config file: $THOUGHT_RECORD_DIR/config.toml, else ~/.thought-record/config.toml."""
    override = os.environ.get(ENV_DIR)
    root = Path(override) if override else Path.home() / ".thought-record"
    return root / "config.toml"


@dataclass
class LLMConfig:
    """[llm] section of config.toml (SPEC.md §8). Disabled by default — fully offline."""

    enabled: bool = False
    provider: str | None = None
    model: str | None = None


@lru_cache(maxsize=1)
def load_llm_config() -> LLMConfig:
    """Load the [llm] section; a missing config file means defaults (enabled = false).

    Cached so repeated calls within one process don't re-read config.toml from disk.
    Tests that change THOUGHT_RECORD_DIR or rewrite config.toml must call
    ``load_llm_config.cache_clear()``.
    """
    path = config_path()
    if not path.is_file():
        return LLMConfig()
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path}: invalid TOML: {exc}") from exc
    raw = data.get("llm", {})
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: [llm] must be a table")
    enabled = raw.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ConfigError(f"{path}: [llm] enabled must be a boolean")
    provider = raw.get("provider")
    if provider is not None and not isinstance(provider, str):
        raise ConfigError(f"{path}: [llm] provider must be a string")
    model = raw.get("model")
    if model is not None and not isinstance(model, str):
        raise ConfigError(f"{path}: [llm] model must be a string")
    return LLMConfig(enabled=enabled, provider=provider, model=model)
