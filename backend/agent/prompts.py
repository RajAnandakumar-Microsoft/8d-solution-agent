"""Backwards-compatible facade over the YAML-backed prompt library.

The actual content lives in ``backend/prompts/golden_prompts.yaml`` and is
loaded via :mod:`backend.agent.prompt_loader`. This module preserves the
classic ``SYSTEM_PROMPT``, ``STEP_PROMPTS``, and ``get_step_prompt(step)``
surface so existing callers keep working unchanged, while adding the
richer :func:`get_rendered_prompt` API for persona-aware composition.
"""

from __future__ import annotations

from backend.agent.prompt_loader import (
    PromptLibrary,
    RenderedPrompt,
    get_prompt_store,
)


def _library() -> PromptLibrary:
    return get_prompt_store().get()


# ── Backwards-compat constants (lazily evaluated via __getattr__) ──


def __getattr__(name: str) -> object:
    if name == "SYSTEM_PROMPT":
        return _library().system_prompt
    if name == "STEP_PROMPTS":
        return {key: cfg.guidance for key, cfg in _library().steps.items()}
    raise AttributeError(f"module 'backend.agent.prompts' has no attribute {name!r}")


# ── Public API ─────────────────────────────────────────────────


def get_step_prompt(step: str) -> str:
    """Return the composed system + step prompt for ``step`` (default persona).

    Preserved for backwards compatibility with :mod:`backend.agent.orchestrator`.
    New callers should prefer :func:`get_rendered_prompt` to also receive
    persona and version metadata.
    """
    return get_rendered_prompt(step).instructions


def get_rendered_prompt(
    step: str,
    persona_override: str | None = None,
) -> RenderedPrompt:
    """Compose the full instructions for a Foundry run, honoring an override.

    Args:
        step: The 8D step identifier (e.g., ``"D3"``).
        persona_override: Optional persona key (e.g., ``"analyst"``).
            When unset, the default persona for ``step`` is used.

    Returns:
        :class:`RenderedPrompt` with composed instructions plus persona
        and prompt-version metadata.
    """
    return get_prompt_store().render(step, persona_override)
