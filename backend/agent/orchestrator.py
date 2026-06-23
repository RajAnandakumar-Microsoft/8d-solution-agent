"""
Agent orchestration for the 8D Solution Agent.

Uses ``AgentsClient`` from ``azure-ai-agents`` v1.x with sub-operations:
  - client.threads.create() / client.messages.create() / client.runs.create_and_process()
  - client.messages.get_last_message_text_by_role() for response extraction
"""

import logging
import re
from typing import Any

from azure.ai.agents import AgentsClient
from azure.identity import DefaultAzureCredential

from backend.agent.config import AppConfig
from backend.agent.prompt_loader import RenderedPrompt
from backend.agent.prompts import get_rendered_prompt
from backend.agent.session import SessionManager
from backend.agent.step_detection import detect_step

logger = logging.getLogger(__name__)

_DRAFT_PATTERN = re.compile(
    r"\[AI[- ]SUGGESTED\s+DRAFT\]\s*\n(.*?)(?:\n\[END\s+DRAFT\]|\Z)",
    re.DOTALL | re.IGNORECASE,
)


class OrchestratorError(Exception):
    """Raised when agent orchestration fails."""


class AgentOrchestrator:
    """
    Orchestrates interactions with the Azure AI Foundry agent.

    Uses ``AgentsClient`` with ``.threads``, ``.messages``, and ``.runs``
    sub-operations for full thread lifecycle management.
    """

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._client: AgentsClient | None = None
        self._sessions = SessionManager()
        self._initialized = False

    @property
    def is_initialized(self) -> bool:
        return self._initialized

    def initialize(self) -> bool:
        """Initialize the AgentsClient with DefaultAzureCredential."""
        try:
            credential = DefaultAzureCredential()
            self._client = AgentsClient(
                endpoint=self._config.azure.project_endpoint,
                credential=credential,
            )
            self._initialized = True
            logger.info(
                "AgentOrchestrator initialized — endpoint=%s, agent_id=%s",
                self._config.azure.project_endpoint,
                self._config.azure.agent_id,
            )
            return True
        except Exception:
            logger.exception("Failed to initialize AgentsClient")
            self._initialized = False
            return False

    def chat(
        self,
        message: str,
        session_id: str | None = None,
        slide_text: str = "",
        step_override: str | None = None,
        persona_override: str | None = None,
    ) -> dict[str, Any]:
        """
        Send a user message to the Foundry agent with 8D step + persona context.

        Creates or reuses a thread, adds the enriched user message,
        runs the agent with step- and persona-specific instructions, and
        extracts the response.
        """
        if not self._initialized or self._client is None:
            raise OrchestratorError("Agent orchestrator is not initialized")

        # Session management
        session = self._sessions.get_or_create_session(session_id)

        # Step detection
        current_step = self._resolve_step(
            step_override, slide_text, session.current_step,
        )
        self._sessions.update_step(session.session_id, current_step)

        # Ensure thread exists for this session
        thread_id = session.thread_id
        if not thread_id:
            thread = self._client.threads.create()
            thread_id = thread.id
            self._sessions.set_thread_id(session.session_id, thread_id)
            logger.info("Created thread %s for session %s", thread_id, session.session_id)

        # Build enriched message with 8D context
        enhanced_message = self._build_enhanced_message(
            message, current_step, slide_text,
        )

        # Add user message to thread
        self._client.messages.create(
            thread_id=thread_id,
            role="user",
            content=enhanced_message,
        )

        # Render step + persona instructions from the Golden Prompt Library.
        # YAML is authoritative — the per-run `instructions` field overrides
        # any default instructions on the Foundry agent.
        rendered: RenderedPrompt = get_rendered_prompt(current_step, persona_override)
        logger.info(
            "Running agent %s on thread %s (step=%s, persona=%s/%s, prompt_v=%s)",
            self._config.azure.agent_id,
            thread_id,
            rendered.step,
            rendered.persona.key,
            rendered.persona.source,
            rendered.prompt_version,
        )

        run = self._client.runs.create_and_process(
            thread_id=thread_id,
            agent_id=self._config.azure.agent_id,
            instructions=rendered.instructions,
            temperature=self._config.agent.temperature,
            max_completion_tokens=self._config.agent.max_tokens,
        )

        logger.info("Run completed — status=%s, run_id=%s", run.status, run.id)

        if run.status != "completed":
            error_info = getattr(run, "last_error", None)
            raise OrchestratorError(
                f"Agent run ended with status '{run.status}': {error_info}"
            )

        # Extract response using the convenience method
        last_msg = self._client.messages.get_last_message_text_by_role(
            thread_id=thread_id,
            role="assistant",
        )

        if last_msg and hasattr(last_msg, "text") and hasattr(last_msg.text, "value"):
            response_text = last_msg.text.value
        elif last_msg:
            response_text = str(last_msg)
        else:
            response_text = "The agent did not generate a response. Please try again."

        has_draft, draft_content = self._extract_draft(response_text)
        self._sessions.increment_message_count(session.session_id)

        # Step detection info for response
        detection = detect_step(slide_text) if slide_text else None
        step_label = detection.label if detection else "Unknown"
        confidence = detection.confidence if detection else 0.0

        return {
            "message": response_text,
            "session_id": session.session_id,
            "step": current_step,
            "step_label": step_label,
            "confidence": confidence,
            "has_draft": has_draft,
            "draft_content": draft_content,
            "persona": {
                "key": rendered.persona.key,
                "label": rendered.persona.label,
                "source": rendered.persona.source,
            },
            "prompt_version": rendered.prompt_version,
        }

    @staticmethod
    def _resolve_step(
        step_override: str | None,
        slide_text: str,
        session_step: str,
    ) -> str:
        if step_override:
            return step_override.upper()
        if slide_text:
            detection = detect_step(slide_text)
            if detection.confidence > 0.0:
                return detection.step.value
        return session_step

    @staticmethod
    def _build_enhanced_message(
        message: str,
        step: str,
        slide_text: str,
    ) -> str:
        parts: list[str] = [
            f"[Current 8D Step: {step}]",
            f"[User Message]\n{message}",
        ]
        if slide_text.strip():
            parts.append(f"\n[Active Slide Content]\n{slide_text}")
        return "\n".join(parts)

    @staticmethod
    def _extract_draft(response_text: str) -> tuple[bool, str | None]:
        match = _DRAFT_PATTERN.search(response_text)
        if match:
            return True, match.group(1).strip()
        return False, None
