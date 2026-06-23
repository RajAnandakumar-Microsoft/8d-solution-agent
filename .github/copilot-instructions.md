
# Purpose

- Provide a single, universal instruction set for building the **8D Solution Agent Proof-of-Concept**.
- The PoC delivers a **PowerPoint-embedded AI coaching agent** that guides quality engineers through the 8D problem-solving methodology using the customer's **existing PowerPoint-based workflow**.
- The agent acts as a **challenger and coach** - it asks probing questions, surfaces gaps, and suggests structured guidance. It is not an autonomous decision-maker or system of record.

# How Copilot Should Behave (Always-On Rules)

- DO follow this document as the single source of truth for all 8D PoC work.
- DO search the codebase for existing patterns before writing new code.
- DO keep changes minimal and aligned to existing style.
- DON'T assume APIs, SDKs, or conventions without verification.
- DO bias toward the simplest implementation that demonstrates the capability.
- DO avoid introducing production-hardening unless explicitly requested.
- DO preserve TODO comment structures and instructional comments.
- DO read `docs/wireframes.md` before making UI decisions - it is the approved UX spec.
- DO reference sample decks in `references/` when building step-detection or parsing logic.

# Scope & Non-Goals (PoC Only)

- This is a **Proof-of-Concept**, not a production system.
- The PoC is intended to:
  - Demonstrate feasibility and value of AI-assisted 8D coaching.
  - Explore interaction patterns within PowerPoint.
  - Validate the end-to-end architecture direction.
- Explicit non-goals:
  - Full EQMS replacement.
  - End-to-end automation of the 8D process.
  - Autonomous approval, submission, or closure of 8D records.
  - Production hardening, SLAs, or scale guarantees.
  - Integration with EQMS, Jira, ServiceNow, or proprietary production tools.
  - Automatic persistence outside PowerPoint.

# Default Assumptions

- This repository contains **agentic Proof-of-Concepts** unless explicitly labeled "Production".
- Code and prompts prioritize:
  - Explainability
  - Correctness
  - Conservative behavior
- **PowerPoint remains the system of record** for all 8D artifacts.
- Human users retain final control over all decisions and content insertion.

# Customer Context

- The customer uses the **8D methodology** (Eight Disciplines) for structured problem solving across global manufacturing quality operations.
- Current workflow:
  - Quality engineers author 8D reports as **PowerPoint decks** stored in **SharePoint**.
  - Each deck follows a D1-D8 structure (Team Formation through Closure).
  - **Hundreds of users** globally create **thousands of historical 8D reports**.
- Pain points the agent addresses:
  - Inconsistent quality and rigor across 8D reports.
  - Root cause analyses that lack depth (shallow 5-Why, missing evidence).
  - No systematic reuse of knowledge from prior 8Ds.
  - Time-consuming manual review by quality managers.
- Agent value proposition:
  - **Guide** users through each 8D step with targeted questions.
  - **Challenge** weak logic and missing data before submission.
  - **Surface** relevant historical 8Ds for knowledge reuse.
  - **Standardize** RCA methods (5-Why, Fishbone/Ishikawa, Fault Tree).

# Functional Requirements

## Core (V1 / PoC)

1. **Guided 8D workflow coaching** - Step-aware guidance for D0 through D8.
2. **Step context detection** - Automatically identify the active 8D phase from slide content; allow user override.
3. **AI-driven questioning** - Ask probing, challenger-style questions to strengthen each step.
4. **RCA method support** - Structured guidance for 5-Why analysis, Fishbone/Ishikawa diagrams, and Fault Tree exploration.
5. **Slide completeness scoring** - Heuristic assessment of gaps per step (displayed as progress bar).
6. **Draft artifact generation** - Generate AI-suggested content (root cause statements, corrective actions, structured bullets) for user review.
7. **User-controlled insertion** - All AI-generated content requires explicit user action (Insert / Edit / Discard) via Office.js.
8. **Step navigator** - Visual progress tracker across all 8 disciplines (complete, current, pending).
9. **Ambiguity resolution** - When step detection is uncertain, present a clarification UI before generating guidance.

## Extended (V1 stretch / V2)

10. **RAG over historical 8Ds** - Search the historical 8D corpus for similar problems, root causes, and corrective actions.
11. **DFMEA / PFMEA retrieval** - Ground agent reasoning in failure mode analysis documents.
12. **Metadata extraction and validation** - Capture structured metadata from 8D decks for audit trail.
13. **Trend analysis** - Identify recurring failure modes across historical data (V2, requires Dataverse/Fabric).

# Non-Functional Requirements

- **PowerPoint-native experience** - Office Add-in with task pane and custom ribbon tab.
- **Human-in-control** - No auto-publishing; all slide modifications require explicit user action.
- **Scalable to many concurrent users** - Architecture must support concurrent usage at scale (production consideration).
- **Secure, role-based access** - Entra ID (Azure AD) authentication; respect SharePoint permissions.
- **Global deployment readiness** - Data residency and compliance considerations for multinational deployment.
- **All AI content clearly labeled** - Every AI-suggested draft must carry a visible "AI-suggested" badge.

# PoC-Specific Assumptions (8D Use Case)

- Input artifact:
  - Existing **8D PowerPoint decks**, potentially in-progress.
  - Decks follow a recognizable but not strictly enforced structure.
  - Reference sample decks are available in `references/` for development and testing.
- The agent operates **within the context of the current slide / 8D step**.
- The agent MAY:
  - Read slide content via Office.js APIs.
  - Suggest content, diagrams, or questions.
  - Generate draft artifacts for review.
  - Search historical 8D data when RAG is enabled.
- The agent MUST NOT:
  - Automatically advance 8D steps.
  - Finalize language without user confirmation.
  - Modify slides without explicit user action (Insert button).
  - Access customer production SharePoint tenants (PoC uses curated sample data).

# User Interaction Model

- The agent behaves as a **step-aware 8D coach**, not a generic chatbot.
- Interaction principles:
  - **Contextual:** grounded in the active 8D step.
  - **Inquisitive:** asks clarifying and probing questions.
  - **Challenging:** surfaces weak logic or missing data.
  - **Assistive:** proposes structured guidance, not answers.
- The agent should:
  - Encourage critical thinking.
  - Highlight gaps and inconsistencies.
  - Suggest next actions, not mandates.
  - Use hedged, questioning language - never declarative root causes.
- UX screens are defined in `docs/wireframes.md`:
  - Screen 1: PowerPoint with Ribbon Entry
  - Screen 2: Task Pane - Step Detected (Initial Load)
  - Screen 3: Task Pane - Active Conversation
  - Screen 4: Task Pane - AI-Suggested Draft with Insert/Edit/Discard
  - Screen 5: Task Pane - Step Navigator (All 8 Disciplines)
  - Screen 6: Task Pane - Ambiguous Step (Clarification Request)

# Agent Responsibilities (8D PoC)

## 1. Step Context Understanding

- Identify the current 8D phase (D1-D8) from slide content using text parsing and heuristics.
- Support user override via dropdown when auto-detection is ambiguous.
- Maintain conversational awareness of the active step across turns.

## 2. Reasoning & Guidance

- Evaluate step completeness and logical rigor.
- Ask targeted questions (e.g., "Why?", "What evidence supports this?", "Is this verified or hypothetical?").
- Apply 8D-specific thinking patterns:
  - 5-Why analysis - drill into causal chains.
  - Cause-and-effect reasoning - Fishbone/Ishikawa structure.
  - Fault-tree style exploration - systematic elimination.
- Flag:
  - Missing inputs for the current step.
  - Weak causal links or logical gaps.
  - Assumptions presented as facts.
  - Detection gaps (e.g., D4 escape point not addressed).

## 3. Tool-Assisted Generation (Guarded)

- Generate **draft artifacts only**, such as:
  - Root cause statements
  - Fishbone diagram structures
  - Cause-and-effect diagrams
  - Corrective action proposals
  - Structured bullet suggestions
- All generated outputs must be:
  - Clearly labeled as AI-suggested.
  - Reviewable and editable by the user before insertion.
- The agent must never imply finality or correctness.

## 4. Output Control

- Provide insertable snippets, not direct edits.
- Support user-driven insertion into slides via Office.js `insertText` / `insertImage` APIs.
- Maintain a clear separation between:
  - User-authored content (existing slide content)
  - AI-suggested content (task pane drafts)

## 5. Knowledge Retrieval (When RAG Enabled)

- Search historical 8D artifacts for similar problems, root causes, and corrective actions.
- Ground responses with citations (file name, 8D ID, relevant section).
- Never present retrieved content as the agent's own analysis.

# Architecture

## High-Level Flow

```
PowerPoint Add-in (Office.js)
    | HTTPS + OAuth 2.0
FastAPI Backend (Python 3.10+)
    | Azure AI Foundry SDK
Agent Orchestration (Responses API)
    | Tool calls
+---------------------------+
|  Azure AI Search (RAG)    | <- Hybrid search (keyword + vector)
|  SharePoint (Graph API)   | <- Historical 8D decks, DFMEA/PFMEA
+---------------------------+
```

## Layer Responsibilities

| Layer | Technology | Responsibility |
|-------|-----------|----------------|
| **UI** | Office Add-in (React + TypeScript) | Task pane, ribbon tab, slide reading, content insertion via Office.js |
| **API** | FastAPI (Python, async) | Request routing, session management, auth validation |
| **Agent** | Azure AI Foundry (Responses API) | Multi-turn reasoning, tool orchestration, 8D coaching logic |
| **Retrieval** | Azure AI Search | Hybrid search over indexed 8D documents |
| **Data** | SharePoint via Graph API | Source of truth for 8D decks and quality documents |
| **Auth** | Entra ID (Azure AD) | OAuth 2.0 for add-in to backend; managed identity for backend to Azure services |

## Separation of Concerns - REQUIRED

- UI handles interaction and slide I/O only.
- Backend handles routing and session state only.
- Agent handles reasoning and tool orchestration only.
- Models handle generation only.
- No business logic in the UI layer.

# Technology Standards

## Language & Runtime

- **Backend:** Python 3.10+ is standard.
- **Frontend (Add-in):** React + TypeScript with Office.js.
- **Framework:** Microsoft Agent Framework is required for the agent layer.

## Clients / API Surfaces

- Preferred client for agents: `AzureOpenAIResponsesClient` with the Responses API.
- Allowed agent host path: `ChatAgent` + `AzureAIAgentClient` only when targeting the Foundry Agent Service.
- DON'T use `AzureOpenAIChatClient` (legacy Chat Completions).

## Foundry SDK Usage

- Foundry SDK (current GA / classic Foundry projects): use `AIProjectClient` for project setup, then an OpenAI-compatible client for models/agents via the project endpoint.
- SDK versioning: 1.x targets Foundry classic; 2.x preview targets new Foundry. Match sample code to installed SDK.

## Tooling Conventions

- Tool decorator: use `@ai_function` for agent tools; docstring becomes the tool description.
- Tool descriptions MUST be explicit and accurate (avoid vague descriptions).

## Stack by Layer

| Layer | Technology | Notes |
|-------|-----------|-------|
| Backend API | FastAPI (async) | Required for this PoC |
| Frontend | React + TypeScript | Office Add-in task pane |
| Data (PoC) | Sample 8D decks from `references/` | JSON fixtures for local dev; Azure AI Search for indexed retrieval |
| Data (Production) | SharePoint via Graph API to Azure AI Search | Hybrid keyword + vector indexing |
| Observability | OpenTelemetry; App Insights | Optional but recommended |
| CLI tooling | Typer + Rich | For dev/test utilities |

# Authentication

## PoC Rules

- Prefer Entra ID (DefaultAzureCredential / AzureCliCredential) when supported end-to-end.
- Office Add-in authenticates users via MSAL.js with OAuth 2.0 authorization code flow.
- Backend validates tokens from the add-in and uses on-behalf-of (OBO) flow for downstream Graph API calls.
- For PoC shortcuts, API-key auth is permitted for backend endpoints during local development.
- Never hardcode secrets. Store secrets in env vars locally and Key Vault in Azure when deployed.
- Never pass secrets via prompts. Do not embed secrets in agent messages or tool outputs.

# RAG Configuration - REQUIRED for This PoC

- RAG is a **core requirement** for this PoC (confirmed Feb 26 and Mar 18 meetings).
- **Data sources for retrieval:**
  - Historical 8D PowerPoint decks (thousands of documents).
  - Curated "gold standard" 8D cases.
  - DFMEA / PFMEA documents.
  - Internal quality library.
- **Indexing approach (Microsoft best practice):**
  - Use **Azure AI Search** with hybrid indexing (keyword + vector).
  - Generate embeddings via Azure OpenAI Embeddings API.
  - Chunk documents by 8D step (D1-D8 sections) for granular retrieval.
  - Preserve metadata: 8D ID, product line, failure mode, date, site.
- **Retrieval rules:**
  - Use hybrid search (keyword + semantic) for robust results.
  - Return top-k relevant chunks with source citations.
  - Ground all responses - never generate claims without retrieved evidence.
  - Citations must include: file name, 8D ID, and relevant section/step.
- **RAG Triad evaluation (Microsoft best practice):**
  - **Retrieval quality:** Are the most relevant documents fetched?
  - **Groundedness:** Are responses consistent with retrieved content?
  - **Relevance:** Are user queries satisfactorily answered?
  - Evaluate these metrics before demo and on an ongoing basis using Azure AI Foundry evaluation tools.

# Agent Guardrails - REQUIRED

- The agent MUST NOT:
  - Fabricate facts or data.
  - Treat assumptions as truth.
  - Present suggestions as validated outcomes.
  - Declare root causes - only propose hypotheses for user validation.
  - Auto-insert content into slides.
- The agent MUST:
  - Surface uncertainty explicitly.
  - Prefer questions over assertions.
  - Defer final judgment to the human user.
  - Label all AI-generated content with "AI-suggested" markers.
  - Include source citations when using retrieved content.
- Conservative behavior is the default.

# Clarifying Question Policy - REQUIRED

- If step context or intent is ambiguous:
  - Ask a clarifying question before generating output.
  - Present step selection UI (Screen 6 in wireframes) when auto-detection confidence is low.
- Prefer **one concise, step-specific question at a time**.
- When possible, suggest common follow-ups proactively.
- Examples:
  - "Is this a proposed or verified root cause?"
  - "Has this corrective action been validated yet?"
  - "Which 8D step are you working on right now?"

# Agent vs Direct LLM Usage

- Use an agent when:
  - Multi-turn context is required.
  - Step-aware reasoning is needed.
  - Tool orchestration is involved (RAG search, slide parsing).
- Use direct LLM calls only for:
  - Single-turn generation (e.g., formatting a bullet list).
  - Summarization of retrieved documents.
  - Classification tasks (e.g., step detection from slide text).

# Deployment Constraints

- Local or Azure-hosted PoC only.
- No production deployment assumptions.
- Keep infrastructure minimal and demo-friendly.
- Backend: Azure Container Apps or App Service (FastAPI).
- Retrieval: Azure AI Search (free or basic tier for PoC).
- Models: Azure AI Foundry project with deployed model endpoint.
- Add-in: Sideloaded for development; centralized deployment for pilot.
- Prefer managed identity for Azure resources where supported.

# Coding Standards

## Typing, Formatting, Async Rules

- All functions and methods MUST include type hints.
- Use Pydantic models for validation and API request/response schemas.
- Formatting and linting:
  - Use Ruff for lint and format.
  - Line length: 88.
  - Import order: standard library, then third-party, then local.
- Naming conventions:
  - snake_case for functions/variables.
  - PascalCase for classes.
  - UPPER_SNAKE_CASE for constants.
- Async rules:
  - FastAPI routes MUST be async; all I/O MUST be awaited.
  - CLI tools SHOULD be synchronous unless concurrently calling external APIs.
- Classes vs functions:
  - Prefer functions.
  - Use classes only for stateful clients, Pydantic/dataclasses, or complex state.
- Agent threading:
  - Always pass `thread` to `agent.run()` as a keyword argument.
- Entry points:
  - Use `asyncio.run()` for async entry points.
- Documentation:
  - Public functions/classes MUST have docstrings.
  - Complex logic MUST include short "why" comments.
- Favor clarity over cleverness.
- Avoid over-engineering.
- Preserve explicit TODOs and instructional comments.

## Frontend (Office Add-in) Standards

- Use functional React components with hooks.
- Use TypeScript strict mode.
- Office.js API calls must be wrapped in `Office.onReady()`.
- All Office.js operations must handle `OfficeExtension.Error` gracefully.
- Task pane width: 320px fixed.
- Follow Fluent UI React components for consistent M365 look and feel.

# Security & Secrets

- Never hardcode secrets.
- Store secrets in environment variables.
- Use dotenv locally; keep `.env` out of version control and provide `.env.example`.
- Validate and sanitize all user inputs before sending to LLMs.
- Validate file paths to prevent path traversal.
- Validate URL inputs to prevent SSRF where applicable.
- Prevent command injection; never use `shell=True`.
- Office Add-in must use HTTPS exclusively.
- Implement Content Security Policy (CSP) headers for the add-in.

# Error Handling & Logging

- Wrap all external I/O in try/except blocks.
- Surface meaningful error messages to the user (not raw stack traces).
- Use the logging module (Python) or structured console logging (TypeScript); never use print for errors.
- Include operation context in logs (what failed, inputs, step context).
- Log agent tool invocations (tool name, latency, returned counts) for observability.
- Do not log raw slide content or user PII.

# Testing Expectations

- Use pytest (backend) and Jest (frontend).
- Use pytest-cov with `.coveragerc`.
- Coverage expectations:
  - Demo / Prototype: minimum 40%.
  - Production: minimum 80%.
- Tests must pass before merging.
- Entry points and scripts may be excluded via `.coveragerc`.
- Test 8D step detection logic against sample decks in `references/`.

# Before Writing/Editing Code Checklist

- Read this document fully before starting.
- Review `docs/wireframes.md` for approved UX patterns.
- Review sample 8D decks in `references/` for slide structure assumptions.
- Search the codebase for existing patterns before writing new code.
- Confirm correct client class and API surface for the chosen approach.
- Ensure `az login` has been run before executing Azure-authenticated scripts.
- Confirm Foundry region supports required model deployments.
- Confirm PoC mode: sample datasets from `references/`; no customer production SharePoint calls.

# Decisions & Rationale

| Decision | Rationale |
|----------|-----------|
| Preserve PowerPoint as the primary workflow surface | Minimizes disruption; hundreds of users already work in PPT; accelerates adoption |
| Agent acts as a challenger, not an executor | Aligns with quality standards, compliance requirements, and human accountability |
| Custom PowerPoint Add-in over Copilot Studio | Only option that meets all must-have requirements (PPT embedding, step awareness, custom UI) - validated Mar 10 & Mar 18 |
| Azure AI Foundry over Azure OpenAI Service | Multi-provider model support, project alignment, built-in evaluation and monitoring |
| Responses API over Chat Completions | Modern, recommended API surface; better tool calling support |
| RAG with Azure AI Search (hybrid) | Hybrid keyword + vector search provides robust retrieval across diverse 8D terminology |
| FastAPI for backend | Async-native, lightweight, well-suited for agent orchestration APIs |
| React + TypeScript for add-in | Standard Office Add-in stack; Fluent UI component library for M365 consistency |
| Entra ID authentication | Enterprise-grade SSO; integrates with SharePoint permissions and Graph API |
| Sample data for PoC (not production SharePoint) | Avoids customer tenant dependencies during development; curated decks in `references/` |

# Reference Documents

| Document | Location | Purpose |
|----------|----------|---------|
| UX Wireframes | `docs/wireframes.md` | Approved task pane screens and interaction patterns |
| Codebase Walkthrough | `docs/codebase-walkthrough.md` | File-by-file tour of the implementation |
| Architecture | `docs/architecture.md` | System diagrams, request flow, trust boundaries |

> Note: Sample 8D decks, the 8D training deck, the solutions proposal, and process-flow diagrams used during development are **not included in this public repository** (they contain customer-confidential material). Provide your own representative 8D decks to exercise step detection and RAG.
