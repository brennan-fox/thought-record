import tomllib
from importlib.resources import files

EXPECTED_SECTION_ORDER = [
    "situation",
    "automatic_thoughts",
    "emotions",
    "evidence_for",
    "evidence_against",
    "balanced_thought",
]


def _load_flow() -> dict:
    flow_file = files("thought_record") / "flows" / "thought_record.toml"
    with flow_file.open("rb") as f:
        return tomllib.load(f)


def test_flow_toml_parses_with_expected_sections_in_order() -> None:
    flow = _load_flow()
    sections = flow["section"]
    assert [s["key"] for s in sections] == EXPECTED_SECTION_ORDER


def test_every_section_has_nonempty_key_and_question() -> None:
    for section in _load_flow()["section"]:
        assert section["key"].replace("_", "").isalnum()
        assert isinstance(section["question"], str) and section["question"]


# Allowed fields per SPEC.md §6 flow file schema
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
