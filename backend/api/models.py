"""
Pydantic models for API request and response schemas.

All models use strict validation to ensure data integrity
between the Office Add-in and the backend.
"""

from pydantic import BaseModel, Field


# ── Request Models ──────────────────────────────────────────────


class ChatRequest(BaseModel):
    """Request body for the chat endpoint."""

    message: str = Field(..., description="User message from the task pane chat input")
    slide_text: str = Field(
        default="",
        description="Raw text content from the currently active PowerPoint slide",
    )
    step_override: str | None = Field(
        default=None,
        description="User-selected 8D step override (D0-D8), bypasses auto-detection",
    )
    persona_override: str | None = Field(
        default=None,
        description=(
            "Optional persona key (interviewer, analyst, verifier, coach). "
            "When unset, the default persona for the active step is used."
        ),
    )
    session_id: str | None = Field(
        default=None,
        description="Session ID for multi-turn conversation continuity",
    )


class AnalyzeRequest(BaseModel):
    """Request body for slide analysis (step detection + completeness)."""

    slide_text: str = Field(
        ..., description="Raw text content from the active PowerPoint slide"
    )


class SearchRequest(BaseModel):
    """Request body for historical 8D search."""

    query: str = Field(..., description="Natural language search query")
    step_filter: str | None = Field(
        default=None,
        description="Filter results to a specific 8D step (D0-D8)",
    )
    top_k: int = Field(
        default=5, ge=1, le=20,
        description="Number of results to return",
    )


# ── Response Models ─────────────────────────────────────────────


class StepDetection(BaseModel):
    """Detected 8D step information."""

    step: str = Field(..., description="Detected 8D step (D0-D8 or UNKNOWN)")
    label: str = Field(..., description="Human-readable step label")
    confidence: float = Field(
        ..., ge=0.0, le=1.0, description="Detection confidence score"
    )


class CompletenessAssessment(BaseModel):
    """Step completeness assessment."""

    score: float = Field(
        ..., ge=0.0, le=1.0, description="Completeness score (0.0 to 1.0)"
    )
    present: list[str] = Field(
        default_factory=list, description="Elements detected in the slide"
    )
    missing: list[str] = Field(
        default_factory=list, description="Elements missing from the slide"
    )
    suggestions: list[str] = Field(
        default_factory=list, description="Coaching suggestions for missing elements"
    )


class AnalyzeResponse(BaseModel):
    """Response from slide analysis."""

    detection: StepDetection
    completeness: CompletenessAssessment


class PersonaInfo(BaseModel):
    """Persona metadata included with chat responses for UI badging."""

    key: str = Field(..., description="Persona identifier (e.g., 'analyst')")
    label: str = Field(..., description="Human-readable persona label")
    source: str = Field(
        ...,
        description="How the persona was selected: 'auto', 'override', or 'fallback'",
    )


class ChatResponse(BaseModel):
    """Response from the chat endpoint."""

    message: str = Field(..., description="Agent response text")
    step: StepDetection
    session_id: str = Field(..., description="Session ID for continuity")
    has_draft: bool = Field(
        default=False,
        description="Whether the response contains an AI-suggested draft for insertion",
    )
    draft_content: str | None = Field(
        default=None,
        description="AI-suggested draft content (if has_draft is True)",
    )
    persona: PersonaInfo | None = Field(
        default=None,
        description="Persona that handled the response (auto-selected by step or overridden)",
    )
    prompt_version: str | None = Field(
        default=None,
        description="Version of the Golden Prompt Library that produced this response",
    )


class SearchResult(BaseModel):
    """A single search result from historical 8D data."""

    title: str
    eightd_id: str
    step: str
    snippet: str
    relevance_score: float
    source_file: str


class SearchResponse(BaseModel):
    """Response from historical 8D search."""

    results: list[SearchResult] = Field(default_factory=list)
    total_count: int = Field(default=0)
    query: str


class HealthResponse(BaseModel):
    """Health check response."""

    status: str = "ok"
    agent_connected: bool = False
    retrieval_available: bool = Field(
        default=False,
        description="Whether server-side retrieval (Foundry IQ) is available — tied to agent connectivity",
    )


class ParseFileRequest(BaseModel):
    """Request body for PPTX file parsing."""

    file_base64: str = Field(
        ..., description="Base64-encoded PPTX file content"
    )


class SlideContent(BaseModel):
    """Parsed content from a single slide."""

    slide_index: int = Field(..., description="1-based slide index")
    text: str = Field(..., description="All text content from the slide")


class ParseFileResponse(BaseModel):
    """Response from PPTX file parsing."""

    slides: list[SlideContent] = Field(default_factory=list)
    total_slides: int = Field(default=0)
