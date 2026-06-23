"""Tests for the YAML-backed Golden Prompt Library loader and store."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from backend.agent.prompt_loader import (
    DEFAULT_PROMPT_FILE,
    PromptLibrary,
    PromptLibraryStore,
    get_prompt_store,
    reset_prompt_store_for_tests,
)


# ── Real YAML smoke tests ───────────────────────────────────────


def test_default_yaml_loads_and_validates() -> None:
    """The shipped golden_prompts.yaml must always validate."""
    lib = PromptLibrary.model_validate(
        _read_yaml_dict(DEFAULT_PROMPT_FILE),
    )
    assert lib.version
    assert lib.system_prompt
    assert set(lib.personas) >= {"interviewer", "analyst", "verifier", "coach"}
    assert set(lib.steps) >= {f"D{i}" for i in range(9)}
    assert set(lib.default_persona_by_step) == {f"D{i}" for i in range(9)}


def test_get_prompt_store_lazy_singleton(tmp_path: Path) -> None:
    """Module-level store should auto-init from default YAML."""
    reset_prompt_store_for_tests(None)
    store = get_prompt_store()
    assert store.get().version
    # second call returns the same instance
    assert get_prompt_store() is store


# ── Render() tests ──────────────────────────────────────────────


def test_render_default_persona_for_each_step(tmp_path: Path) -> None:
    store = PromptLibraryStore(DEFAULT_PROMPT_FILE)
    expected = {
        "D0": "interviewer",
        "D1": "interviewer",
        "D2": "analyst",
        "D3": "analyst",
        "D4": "analyst",
        "D5": "verifier",
        "D6": "verifier",
        "D7": "coach",
        "D8": "coach",
    }
    for step, persona_key in expected.items():
        rendered = store.render(step)
        assert rendered.step == step
        assert rendered.persona.key == persona_key
        assert rendered.persona.source == "auto"
        # System prompt must always be included regardless of persona
        assert "8D Solution Agent" in rendered.instructions
        # Persona style must be included
        assert "Persona" in rendered.instructions
        # Step guidance must be included
        assert step in rendered.instructions


def test_render_respects_persona_override() -> None:
    store = PromptLibraryStore(DEFAULT_PROMPT_FILE)
    rendered = store.render("D3", persona_override="coach")
    assert rendered.persona.key == "coach"
    assert rendered.persona.source == "override"


def test_render_unknown_persona_falls_back_to_auto() -> None:
    store = PromptLibraryStore(DEFAULT_PROMPT_FILE)
    rendered = store.render("D3", persona_override="not-a-real-persona")
    assert rendered.persona.source == "auto"


def test_render_unknown_step_uses_fallback_but_keeps_system_prompt() -> None:
    store = PromptLibraryStore(DEFAULT_PROMPT_FILE)
    rendered = store.render("D9")
    assert rendered.step == "UNKNOWN"
    assert "8D Solution Agent" in rendered.instructions
    assert "unclear" in rendered.instructions.lower()
    # Persona must still be a real persona (fallback or auto), not blank
    assert rendered.persona.key
    assert rendered.persona.label


# ── Negative / validation tests ─────────────────────────────────


def _write(path: Path, body: str) -> Path:
    path.write_text(textwrap.dedent(body), encoding="utf-8")
    return path


@pytest.fixture
def base_yaml() -> str:
    return textwrap.dedent(
        """
        version: "1.0"
        system_prompt: "You are the agent."
        personas:
          interviewer: {label: "Interviewer", description: "x", style: "be open"}
          analyst:     {label: "Analyst",     description: "x", style: "be sharp"}
          verifier:    {label: "Verifier",    description: "x", style: "verify"}
          coach:       {label: "Coach",       description: "x", style: "coach"}
        default_persona_by_step:
          D0: interviewer
          D1: interviewer
          D2: analyst
          D3: analyst
          D4: analyst
          D5: verifier
          D6: verifier
          D7: coach
          D8: coach
        steps:
          D0: {label: "D0", guidance: "g0"}
          D1: {label: "D1", guidance: "g1"}
          D2: {label: "D2", guidance: "g2"}
          D3: {label: "D3", guidance: "g3"}
          D4: {label: "D4", guidance: "g4"}
          D5: {label: "D5", guidance: "g5"}
          D6: {label: "D6", guidance: "g6"}
          D7: {label: "D7", guidance: "g7"}
          D8: {label: "D8", guidance: "g8"}
        """
    )


def test_minimal_valid_yaml_loads(tmp_path: Path, base_yaml: str) -> None:
    path = _write(tmp_path / "p.yaml", base_yaml)
    store = PromptLibraryStore(path)
    assert store.get().version == "1.0"


def test_missing_step_d5_is_rejected(tmp_path: Path, base_yaml: str) -> None:
    broken = base_yaml.replace(
        '  D5: {label: "D5", guidance: "g5"}\n',
        "",
    )
    path = _write(tmp_path / "p.yaml", broken)
    with pytest.raises(Exception, match=r"D5"):
        PromptLibraryStore(path)


def test_unknown_step_d9_is_rejected(tmp_path: Path, base_yaml: str) -> None:
    broken = base_yaml + '  D9: {label: "D9", guidance: "rogue"}\n'
    path = _write(tmp_path / "p.yaml", broken)
    with pytest.raises(Exception, match=r"D9"):
        PromptLibraryStore(path)


def test_invalid_persona_reference_in_mapping_is_rejected(
    tmp_path: Path, base_yaml: str,
) -> None:
    broken = base_yaml.replace("  D0: interviewer", "  D0: not_a_persona")
    path = _write(tmp_path / "p.yaml", broken)
    with pytest.raises(Exception, match=r"not_a_persona"):
        PromptLibraryStore(path)


def test_extra_top_level_key_is_rejected(tmp_path: Path, base_yaml: str) -> None:
    broken = base_yaml + "rogue_top_key: 42\n"
    path = _write(tmp_path / "p.yaml", broken)
    with pytest.raises(Exception):
        PromptLibraryStore(path)


def test_empty_yaml_is_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path / "empty.yaml", "")
    with pytest.raises(Exception):
        PromptLibraryStore(path)


# ── replace() atomic write ──────────────────────────────────────


def test_replace_with_invalid_yaml_keeps_old_library(
    tmp_path: Path, base_yaml: str,
) -> None:
    path = _write(tmp_path / "p.yaml", base_yaml)
    store = PromptLibraryStore(path)
    original_version = store.get().version

    with pytest.raises(ValueError):
        store.replace("this: is: not: valid")

    assert store.get().version == original_version
    # File on disk should be unchanged
    assert "version" in path.read_text(encoding="utf-8")


def test_replace_with_valid_yaml_swaps_in_memory_and_on_disk(
    tmp_path: Path, base_yaml: str,
) -> None:
    path = _write(tmp_path / "p.yaml", base_yaml)
    store = PromptLibraryStore(path)
    new_yaml = base_yaml.replace('version: "1.0"', 'version: "2.0"')

    result = store.replace(new_yaml)

    assert result.version == "2.0"
    assert store.get().version == "2.0"
    assert 'version: "2.0"' in path.read_text(encoding="utf-8")


# ── helpers ─────────────────────────────────────────────────────


def _read_yaml_dict(path: Path) -> dict:
    import yaml

    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)
