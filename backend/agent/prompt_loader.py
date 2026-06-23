"""Loader, validator and runtime store for the 8D Golden Prompt Library.

The library is stored as YAML at ``backend/prompts/golden_prompts.yaml``
and is intended to be editable by Quality Engineering leaders without
code changes (FR-003, NFR-008).

This module provides:

* :class:`PromptLibrary` — strict Pydantic model that validates the YAML
  structure (system prompt, personas, default-persona-by-step mapping,
  per-step guidance).
* :class:`PromptLibraryStore` — thread-safe in-memory cache with reload
  and atomic write semantics. Safe for a single-process FastAPI worker.
  Multi-worker deployments need a shared config store (out of scope for
  the PoC handoff).
* :class:`RenderedPrompt` — composed prompt + metadata (persona, step,
  source, version) returned to the orchestrator so it can pass
  ``instructions`` to the Foundry agent and surface metadata to the UI.
* :func:`get_prompt_store` — module-level lazy singleton so any caller
  (including pre-startup code paths in tests or scripts) sees a valid
  store backed by the default YAML path.
"""

from __future__ import annotations

import logging
import os
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

logger = logging.getLogger(__name__)

# Canonical 8D step keys — must match step_detection.EightDStep and the
# add-in's ALL_STEPS list. UNKNOWN is intentionally not stored in the
# library; render() handles it via an explicit fallback.
CANONICAL_STEPS: tuple[str, ...] = (
    "D0", "D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8",
)

# Resolves to backend/prompts/golden_prompts.yaml regardless of cwd.
DEFAULT_PROMPT_FILE = (
    Path(__file__).resolve().parent.parent / "prompts" / "golden_prompts.yaml"
)


# ── Pydantic models ─────────────────────────────────────────────


class PersonaConfig(BaseModel):
    """A single agent persona — label, description, and behavioral style."""

    model_config = ConfigDict(extra="forbid")

    label: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    style: str = Field(..., min_length=1)


class StepConfig(BaseModel):
    """Per-D-step focus content appended after the persona style."""

    model_config = ConfigDict(extra="forbid")

    label: str = Field(..., min_length=1)
    guidance: str = Field(..., min_length=1)


class PromptLibrary(BaseModel):
    """The full validated prompt library loaded from YAML."""

    model_config = ConfigDict(extra="forbid")

    version: str = Field(..., min_length=1)
    system_prompt: str = Field(..., min_length=1)
    personas: dict[str, PersonaConfig] = Field(..., min_length=1)
    default_persona_by_step: dict[str, str]
    steps: dict[str, StepConfig]

    @model_validator(mode="after")
    def _check_references(self) -> "PromptLibrary":
        # Every D0..D8 must have a step config and a default persona.
        missing_steps = [s for s in CANONICAL_STEPS if s not in self.steps]
        if missing_steps:
            raise ValueError(
                f"Missing step guidance for: {', '.join(missing_steps)}"
            )

        unknown_steps = [s for s in self.steps if s not in CANONICAL_STEPS]
        if unknown_steps:
            raise ValueError(
                f"Unknown step keys (must be D0-D8): {', '.join(unknown_steps)}"
            )

        missing_map = [s for s in CANONICAL_STEPS if s not in self.default_persona_by_step]
        if missing_map:
            raise ValueError(
                f"Missing default_persona_by_step entries for: {', '.join(missing_map)}"
            )

        for step, persona_key in self.default_persona_by_step.items():
            if step not in CANONICAL_STEPS:
                raise ValueError(
                    f"default_persona_by_step references unknown step '{step}' "
                    f"(must be one of {', '.join(CANONICAL_STEPS)})"
                )
            if persona_key not in self.personas:
                raise ValueError(
                    f"default_persona_by_step['{step}'] = '{persona_key}' "
                    f"references an undefined persona. Known: "
                    f"{', '.join(sorted(self.personas))}"
                )

        return self


# ── Rendered prompt + metadata ──────────────────────────────────


@dataclass(frozen=True)
class PersonaInfo:
    """Identity of the persona that handled a given response."""

    key: str
    label: str
    source: Literal["auto", "override", "fallback"]


@dataclass(frozen=True)
class RenderedPrompt:
    """A fully-composed prompt the orchestrator can pass to Foundry as ``instructions``."""

    instructions: str
    step: str
    persona: PersonaInfo
    prompt_version: str


# ── Loader + store ──────────────────────────────────────────────


def _load_yaml(path: Path) -> PromptLibrary:
    """Parse the YAML file at ``path`` and validate it against the schema.

    Raises:
        FileNotFoundError: if ``path`` does not exist.
        ValueError: if the file is empty, malformed YAML, or fails schema
            validation. Callers can rely on a single exception type to
            distinguish "library invalid" from "filesystem unavailable".
    """
    if not path.exists():
        raise FileNotFoundError(f"Prompt library not found at {path}")
    with path.open("r", encoding="utf-8") as fh:
        text = fh.read()
    return _parse_and_validate(text, source=str(path))


def _parse_and_validate(text: str, *, source: str) -> PromptLibrary:
    """Parse YAML text and run schema validation, normalizing exceptions."""
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValueError(f"Malformed YAML in {source}: {exc}") from exc
    if raw is None:
        raise ValueError(f"Prompt library at {source} is empty")
    if not isinstance(raw, dict):
        raise ValueError(
            f"Prompt library at {source} must be a YAML mapping at the top level"
        )
    return PromptLibrary.model_validate(raw)


class PromptLibraryStore:
    """Thread-safe in-memory store for the prompt library.

    Use :func:`get_prompt_store` to access the module-level singleton.
    Construct a fresh instance only in tests or when serving a different
    file path.
    """

    def __init__(self, path: Path | str | None = None) -> None:
        self._path = Path(path) if path else DEFAULT_PROMPT_FILE
        self._lock = threading.RLock()
        self._library: PromptLibrary = _load_yaml(self._path)
        logger.info(
            "Loaded prompt library v%s from %s (%d personas, %d steps)",
            self._library.version,
            self._path,
            len(self._library.personas),
            len(self._library.steps),
        )

    @property
    def path(self) -> Path:
        return self._path

    def get(self) -> PromptLibrary:
        """Return the in-memory library snapshot."""
        with self._lock:
            return self._library

    def reload(self) -> PromptLibrary:
        """Re-read the YAML file from disk into memory."""
        with self._lock:
            new_library = _load_yaml(self._path)
            self._library = new_library
            logger.info("Reloaded prompt library v%s from disk", new_library.version)
            return new_library

    def replace(self, new_yaml_text: str) -> PromptLibrary:
        """Validate ``new_yaml_text``, atomically replace the file, then reload.

        The sequence is intentional:

        1. Parse and validate the incoming YAML (in memory).
        2. Write to a temp file in the same directory.
        3. Atomic rename over the current file.
        4. Reload the in-memory store; rollback if reload fails.

        Raises:
            ValueError: if the YAML is malformed or fails schema validation.
        """
        # Step 1: validate before touching disk
        validated = _parse_and_validate(new_yaml_text, source="<PUT payload>")

        with self._lock:
            previous = self._library
            tmp_path: Path | None = None
            try:
                # Step 2: write to temp file in same dir for atomic rename
                fd, tmp_name = tempfile.mkstemp(
                    prefix=".golden_prompts.", suffix=".yaml.tmp", dir=self._path.parent,
                )
                tmp_path = Path(tmp_name)
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(new_yaml_text)
                    fh.flush()
                    os.fsync(fh.fileno())
                # Step 3: atomic replace (POSIX guarantees atomicity; on Windows
                # os.replace is also atomic for files on the same volume).
                os.replace(tmp_path, self._path)
                tmp_path = None
            except Exception:
                if tmp_path is not None and tmp_path.exists():
                    try:
                        tmp_path.unlink()
                    except OSError:
                        logger.warning("Failed to clean up temp file %s", tmp_path)
                raise

            # Step 4: reload from disk; revert on failure
            try:
                self._library = self.reload()
            except Exception:
                self._library = previous
                logger.exception("Reload after replace failed; reverted in-memory library")
                raise

        logger.info("Prompt library replaced — version=%s", validated.version)
        return validated

    # ── Resolution + rendering ──────────────────────────────────

    def resolve_persona(
        self,
        step: str,
        override: str | None = None,
    ) -> PersonaInfo:
        """Pick the persona for a given step, honoring an explicit override.

        Falls back to the default persona for the step. If the step itself
        is unknown, returns the Interviewer persona if present, otherwise
        the first persona in the library, with source ``"fallback"``.
        """
        with self._lock:
            lib = self._library

            if override:
                key = override.strip().lower()
                persona = lib.personas.get(key)
                if persona is not None:
                    return PersonaInfo(key=key, label=persona.label, source="override")
                logger.warning(
                    "Unknown persona override '%s' — falling back to default", override
                )

            step_key = step.upper() if step else ""
            default_key = lib.default_persona_by_step.get(step_key)
            if default_key and default_key in lib.personas:
                return PersonaInfo(
                    key=default_key,
                    label=lib.personas[default_key].label,
                    source="auto",
                )

            fallback_key = "interviewer" if "interviewer" in lib.personas else next(iter(lib.personas))
            return PersonaInfo(
                key=fallback_key,
                label=lib.personas[fallback_key].label,
                source="fallback",
            )

    def render(
        self,
        step: str,
        persona_override: str | None = None,
    ) -> RenderedPrompt:
        """Compose ``system_prompt + persona.style + step.guidance`` for a run.

        For unknown D-steps, the persona style is still included and a
        safety preamble asks the user which step they are on — global
        safety rules from ``system_prompt`` are never omitted.
        """
        with self._lock:
            lib = self._library
            step_key = step.upper() if step else ""
            persona = self.resolve_persona(step_key, persona_override)

            persona_block = lib.personas[persona.key].style.rstrip()

            step_cfg = lib.steps.get(step_key)
            if step_cfg is not None:
                step_block = step_cfg.guidance.rstrip()
                effective_step = step_key
            else:
                step_block = (
                    "The current 8D step is unclear. Ask the user which D-step "
                    "(D0-D8) they are working on before providing step-specific guidance."
                )
                effective_step = "UNKNOWN"

            instructions = (
                f"{lib.system_prompt.rstrip()}\n\n"
                f"## Persona\n{persona_block}\n\n"
                f"## Active Step Context\n{step_block}"
            )

            return RenderedPrompt(
                instructions=instructions,
                step=effective_step,
                persona=persona,
                prompt_version=lib.version,
            )


# ── Module-level lazy singleton ─────────────────────────────────


_store: PromptLibraryStore | None = None
_store_lock = threading.Lock()


def get_prompt_store() -> PromptLibraryStore:
    """Return the process-wide prompt store, creating it on first access.

    The lazy initializer means callers that run before FastAPI lifespan
    startup (tests, ad-hoc scripts, ``local_coaching`` fallback) still
    get a valid store backed by ``DEFAULT_PROMPT_FILE``.
    """
    global _store
    if _store is None:
        with _store_lock:
            if _store is None:
                _store = PromptLibraryStore(DEFAULT_PROMPT_FILE)
    return _store


def reset_prompt_store_for_tests(store: PromptLibraryStore | None = None) -> None:
    """Test hook to inject or reset the module-level singleton."""
    global _store
    with _store_lock:
        _store = store
