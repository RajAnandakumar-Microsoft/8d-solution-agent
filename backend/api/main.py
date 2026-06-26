"""
FastAPI application entry point for the 8D Solution Agent backend.

Provides REST API endpoints for the PowerPoint Add-in to communicate
with the agent orchestration layer.
"""

import asyncio
import base64
import logging
import sys
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from backend.agent.config import load_config
from backend.agent.orchestrator import AgentOrchestrator, OrchestratorError
from backend.agent.prompt_loader import get_prompt_store
from backend.agent.step_detection import detect_step, get_top_candidates
from backend.agent.coaching import assess_completeness
from backend.agent.local_coaching import generate_local_response
from backend.agent.pptx_parser import parse_pptx_from_bytes
from backend.api.models import (
    AnalyzeRequest,
    AnalyzeResponse,
    ChatRequest,
    ChatResponse,
    CompletenessAssessment,
    HealthResponse,
    ParseFileRequest,
    ParseFileResponse,
    PersonaInfo,
    SearchRequest,
    SearchResponse,
    SlideContent,
    StepDetection,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

# Load configuration
config = load_config()

# ── Agent orchestrator ──────────────────────────────────────────
orchestrator = AgentOrchestrator(config)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: initialize on startup, cleanup on shutdown."""
    # Preload the Golden Prompt Library so a broken YAML fails fast at boot
    # instead of on the first chat request.
    try:
        store = get_prompt_store()
        lib = store.get()
        logger.info(
            "Prompt library v%s loaded — %d personas, %d steps",
            lib.version, len(lib.personas), len(lib.steps),
        )
    except Exception:
        logger.exception("Failed to load Golden Prompt Library at startup")
        raise

    ok = orchestrator.initialize()
    if ok:
        logger.info("Foundry agent connected — ready to serve /chat requests")
    else:
        logger.warning(
            "Foundry agent NOT connected — /chat will use local coaching fallback"
        )
    yield
    logger.info("Application shutting down")


# Create FastAPI app
app = FastAPI(
    title="8D Solution Agent API",
    description="Backend API for the 8D PowerPoint coaching agent",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware for Office Add-in
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.api.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Helpers ─────────────────────────────────────────────────────


def _persona_payload(result: dict) -> PersonaInfo | None:
    raw = result.get("persona")
    if not raw:
        return None
    return PersonaInfo(key=raw["key"], label=raw["label"], source=raw["source"])


def _require_admin_token(authorization: str | None = Header(default=None)) -> None:
    """FastAPI dependency: enforce a bearer token on admin write endpoints.

    The admin API is opt-in via ``ENABLE_ADMIN_API`` and additionally requires
    a matching ``PROMPT_ADMIN_TOKEN``. The token gate keeps the surface safe
    by default — the partner can swap in a richer auth scheme (MSAL, OBO) later
    without changing this contract.
    """
    if not config.admin.enable_admin_api:
        raise HTTPException(status_code=404, detail="Admin API is disabled")
    expected = config.admin.prompt_admin_token
    if not expected:
        raise HTTPException(status_code=503, detail="Admin token is not configured")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    if token != expected:
        raise HTTPException(status_code=403, detail="Invalid admin token")


# ── Endpoints ───────────────────────────────────────────────────


@app.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Health check endpoint for monitoring.

    Retrieval is provided by Foundry IQ bound to the agent — if the agent is
    connected, knowledge-base retrieval is available server-side.
    """
    return HealthResponse(
        status="ok",
        agent_connected=orchestrator.is_initialized,
        retrieval_available=orchestrator.is_initialized,
    )


@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze_slide(request: AnalyzeRequest) -> AnalyzeResponse:
    """
    Analyze slide content to detect the 8D step and assess completeness.

    Called when the user opens the task pane or navigates to a new slide.
    """
    try:
        detection = detect_step(request.slide_text)
        completeness = assess_completeness(detection.step, request.slide_text)

        return AnalyzeResponse(
            detection=StepDetection(
                step=detection.step.value,
                label=detection.label,
                confidence=detection.confidence,
            ),
            completeness=CompletenessAssessment(
                score=completeness.score,
                present=completeness.present,
                missing=completeness.missing,
                suggestions=completeness.suggestions,
            ),
        )
    except Exception as e:
        logger.error("Error analyzing slide: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to analyze slide content")


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    """
    Send a message to the 8D coaching agent.

    Handles multi-turn conversation with step-aware context and persona
    routing (FR-002). Falls back to local coaching when the Foundry agent
    is not connected.
    """
    if not orchestrator.is_initialized:
        # Local coaching fallback — no Foundry needed
        logger.info("Using local coaching fallback (Foundry agent not connected)")
        result = generate_local_response(
            message=request.message,
            slide_text=request.slide_text,
            step_override=request.step_override,
            session_id=request.session_id,
            persona_override=request.persona_override,
        )
        return ChatResponse(
            message=result["message"],
            step=StepDetection(
                step=result["step"]["step"],
                label=result["step"]["label"],
                confidence=result["step"]["confidence"],
            ),
            session_id=result["session_id"],
            has_draft=result["has_draft"],
            draft_content=result.get("draft_content"),
            persona=_persona_payload(result),
            prompt_version=result.get("prompt_version"),
        )

    try:
        result = await asyncio.to_thread(
            orchestrator.chat,
            message=request.message,
            session_id=request.session_id,
            slide_text=request.slide_text,
            step_override=request.step_override,
            persona_override=request.persona_override,
        )
        return ChatResponse(
            message=result["message"],
            step=StepDetection(
                step=result["step"],
                label=result["step_label"],
                confidence=result["confidence"],
            ),
            session_id=result["session_id"],
            has_draft=result["has_draft"],
            draft_content=result["draft_content"],
            persona=_persona_payload(result),
            prompt_version=result.get("prompt_version"),
        )
    except Exception as exc:
        # Fall back to local coaching if Foundry agent fails at runtime
        logger.warning(
            "Foundry agent failed (%s), falling back to local coaching: %s",
            type(exc).__name__, exc,
            exc_info=True,
        )
        result = generate_local_response(
            message=request.message,
            slide_text=request.slide_text,
            step_override=request.step_override,
            session_id=request.session_id,
            persona_override=request.persona_override,
        )
        return ChatResponse(
            message=result["message"],
            step=StepDetection(
                step=result["step"]["step"],
                label=result["step"]["label"],
                confidence=result["step"]["confidence"],
            ),
            session_id=result["session_id"],
            has_draft=result["has_draft"],
            draft_content=result.get("draft_content"),
            persona=_persona_payload(result),
            prompt_version=result.get("prompt_version"),
        )


@app.post("/parse-file", response_model=ParseFileResponse)
async def parse_file(request: ParseFileRequest) -> ParseFileResponse:
    """
    Parse a PPTX file and extract all text content per slide.

    Uses python-pptx to read tables, text boxes, grouped shapes, and
    other content that Office.js cannot access directly.
    """
    try:
        file_bytes = base64.b64decode(request.file_base64)
        slides = await asyncio.to_thread(parse_pptx_from_bytes, file_bytes)
        return ParseFileResponse(
            slides=[
                SlideContent(slide_index=s["slide_index"], text=s["text"])
                for s in slides
            ],
            total_slides=len(slides),
        )
    except Exception as e:
        logger.error("Error parsing PPTX: %s", e, exc_info=True)
        raise HTTPException(status_code=400, detail="Failed to parse PPTX file")


@app.post("/search", response_model=SearchResponse)
async def search_historical(request: SearchRequest) -> SearchResponse:
    """
    Stub endpoint for historical 8D search.

    The PoC delegates retrieval to Foundry IQ (bound to the agent on the
    Azure AI Foundry side). This endpoint is kept as a partner-facing
    surface for the partner to wire to Azure AI Search if they replace Foundry IQ.
    """
    return SearchResponse(
        results=[],
        total_count=0,
        query=request.query,
    )


@app.post("/candidates")
async def get_step_candidates(request: AnalyzeRequest) -> list[dict]:
    """
    Return top-3 candidate step detections for ambiguity resolution.

    Called when step detection confidence is low to populate the
    step-selection UI (Screen 6).
    """
    candidates = get_top_candidates(request.slide_text, top_n=3)
    return [
        {
            "step": c.step.value,
            "label": c.label,
            "confidence": c.confidence,
        }
        for c in candidates
    ]


# ── Golden Prompt Library admin (FR-003, NFR-008) ───────────────


@app.get("/admin/prompts")
async def get_prompts() -> dict:
    """Return the active prompt library (metadata + raw YAML).

    GET is unauthenticated by design — the library is design content, not
    secret material. PUT is gated by ``ENABLE_ADMIN_API`` + bearer token.
    """
    store = get_prompt_store()
    lib = store.get()
    try:
        raw_yaml = store.path.read_text(encoding="utf-8")
    except OSError:
        logger.exception("Failed to read prompt library file from disk")
        raw_yaml = ""
    return {
        "version": lib.version,
        "personas": {key: p.model_dump() for key, p in lib.personas.items()},
        "default_persona_by_step": lib.default_persona_by_step,
        "steps": {key: s.model_dump() for key, s in lib.steps.items()},
        "yaml": raw_yaml,
    }


@app.put("/admin/prompts", dependencies=[Depends(_require_admin_token)])
async def put_prompts(request: Request) -> dict:
    """Replace the prompt library with a new YAML payload.

    Body: raw YAML text (Content-Type may be ``application/x-yaml``,
    ``text/yaml``, or ``text/plain``).

    Validates the payload against the Pydantic schema before touching disk,
    writes atomically via temp file + rename, then hot-reloads the in-memory
    store. If the payload is invalid, the active library is unchanged and
    the response is a 400 with a description of the validation failure.
    """
    body = await request.body()
    yaml_text = body.decode("utf-8")
    if not yaml_text.strip():
        raise HTTPException(status_code=400, detail="Empty YAML payload")
    store = get_prompt_store()
    try:
        new_library = store.replace(yaml_text)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=f"Invalid prompt library: {ve}") from ve
    except Exception as exc:
        logger.exception("Failed to replace prompt library")
        raise HTTPException(status_code=500, detail=f"Internal error: {exc}") from exc
    return {
        "status": "ok",
        "version": new_library.version,
        "personas": len(new_library.personas),
        "steps": len(new_library.steps),
    }
