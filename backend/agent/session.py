"""
Session management for multi-turn agent conversations.

Maintains an in-memory mapping of session_id to conversation state,
including Azure AI Foundry thread IDs for multi-turn continuity.
"""

import logging
from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class SessionState(BaseModel):
    """Conversation state for a single agent session."""

    session_id: str = Field(description="Unique session identifier")
    thread_id: str = Field(default="", description="Azure AI Foundry thread ID")
    current_step: str = Field(
        default="UNKNOWN", description="Current 8D step (D0-D8 or UNKNOWN)"
    )
    message_count: int = Field(
        default=0, description="Number of messages exchanged in this session"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Session creation timestamp",
    )


class SessionManager:
    """
    In-memory session manager for agent conversations.

    Maps session IDs to ``SessionState`` objects that track thread IDs,
    the active 8D step, and message counts.  Thread IDs are set by the
    orchestrator after creating an Azure AI Foundry thread.
    """

    def __init__(self) -> None:
        self._sessions: dict[str, SessionState] = {}

    def create_session(self, session_id: str | None = None) -> SessionState:
        """
        Create a new session with an optional explicit ID.

        If *session_id* is ``None``, a random UUID4 is generated.

        Args:
            session_id: Optional session identifier.

        Returns:
            The newly created ``SessionState``.
        """
        if session_id is None:
            session_id = str(uuid4())

        state = SessionState(session_id=session_id)
        self._sessions[session_id] = state
        logger.info("Created session %s", session_id)
        return state

    def get_session(self, session_id: str) -> SessionState | None:
        """
        Retrieve an existing session by ID.

        Args:
            session_id: The session identifier to look up.

        Returns:
            The ``SessionState`` if found, otherwise ``None``.
        """
        return self._sessions.get(session_id)

    def get_or_create_session(self, session_id: str | None = None) -> SessionState:
        """
        Return an existing session or create a new one.

        If *session_id* is provided and a matching session exists it is
        returned; otherwise a new session is created (using the given ID
        or a generated one).

        Args:
            session_id: Optional session identifier.

        Returns:
            An existing or newly created ``SessionState``.
        """
        if session_id:
            existing = self.get_session(session_id)
            if existing is not None:
                return existing
        return self.create_session(session_id)

    def update_step(self, session_id: str, step: str) -> None:
        """
        Update the active 8D step for a session.

        Args:
            session_id: Target session identifier.
            step: New 8D step value (e.g. ``"D3"``).
        """
        session = self._sessions.get(session_id)
        if session is not None:
            session.current_step = step
            logger.debug("Session %s step → %s", session_id, step)

    def increment_message_count(self, session_id: str) -> None:
        """
        Increment the message counter for a session.

        Args:
            session_id: Target session identifier.
        """
        session = self._sessions.get(session_id)
        if session is not None:
            session.message_count += 1

    def set_thread_id(self, session_id: str, thread_id: str) -> None:
        """
        Associate an Azure AI Foundry thread ID with a session.

        Args:
            session_id: Target session identifier.
            thread_id: Foundry thread ID returned by ``create_thread``.
        """
        session = self._sessions.get(session_id)
        if session is not None:
            session.thread_id = thread_id
            logger.info("Session %s linked to thread %s", session_id, thread_id)
