# Codebase Walkthrough — 8D Solution Agent (PoC)

> **Audience:** Partner engineering team picking up the
> PoC for containerization, hardening, and Phase 1 delivery.
>
> **Companion docs:**
> - [`README.md`](../README.md) — 60-second orientation + run instructions
> - [`.github/copilot-instructions.md`](../.github/copilot-instructions.md) —
>   authoritative spec (FR-001…NFR-008)
> - [`docs/architecture.md`](architecture.md) — request flow, sequence diagrams,
>   trust boundaries
> - [`docs/wireframes.md`](wireframes.md) — the 6 approved task-pane screens

This document is the **file-by-file tour**. Architecture, FRs, and UX live in
the docs above; nothing here is restated, only cross-referenced.

---

## 1. How to use this doc

Three ways to consume it, depending on your role:

| You want to… | Read these sections |
|---|---|
| Run the PoC locally in 10 minutes | [§ Quick start](#-quick-start) |
| Sit in on the deep-dive call | [§ Deep-dive agenda](#2-deep-dive-agenda-90-min) + skim § 4–7 |
| Onboard a new dev to the codebase | § 3 (mental model) → § 4–7 (tour) → § 8 (tests) |
| Plan Phase 1 work | [§ 9 Handoff backlog](#9-handoff-backlog--what-the-partner-owns) |
| Look up "where is X?" | [§ 10 File index](#10-file-index-quick-reference) |

### Quick start

```powershell
# Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn backend.api.main:app --port 8000

# Add-in (separate shell)
cd addin
npm install
npm run dev   # serves https://localhost:3000

# Sideload manifest.xml in PowerPoint:
#   Insert → My Add-ins → Upload My Add-in → addin/manifest.xml
```

---

## 2. Deep-dive agenda (90 min)

| Time | Phase | Deliverable |
|---|---|---|
| 0:00–0:10 | **The "why"** — problem, user journey, FRs | Shared mental model |
| 0:10–0:25 | **Live demo** — end-to-end run, narrate state | "It works" baseline |
| 0:25–0:35 | **Architecture map** — whiteboard `docs/architecture.md` | One picture both sides agree on |
| 0:35–1:10 | **Code walk** — § 4–7 of this doc, top-down | Every file accounted for |
| 1:10–1:25 | **Tests + ops** — `pytest`, admin API, env vars, fail-fast points | Confidence in CI plan |
| 1:25–1:30 | **Handoff backlog** — § 9 | Clear next-week priorities |

Pre-call checklist:

- [ ] Both servers running (`/health` returns `agent_connected: true`)
- [ ] `pytest backend/tests -v` shows 22/22 green
- [ ] PowerPoint sideload tested on the demo machine
- [ ] Backup screen-recording of the demo (in case live sideload hiccups)

---

## 3. The mental model

Three colors of code:

```
PowerPoint  ──(Office.js)──▶  React task pane  ──(HTTPS JSON)──▶  FastAPI
                                                                    │
                                                  Golden Prompts ◀──┤
                                                  Foundry Agent  ◀──┘
```

| Color | Lives in | Owned by |
|---|---|---|
| **Add-in** (TypeScript / React) | `addin/` | App/UX team |
| **Backend** (Python / FastAPI) | `backend/api/`, `backend/agent/` | App team |
| **Behavior contract** (YAML) | `backend/prompts/golden_prompts.yaml` | QE leaders |

The behavior contract is the headline feature: **editing one YAML file changes
the agent's behavior — no redeploy.** Everything else is plumbing in service of
that. Read § 7 first if you only have 10 minutes.

---

## 4. The spec layer — what the agent must do

> Start here. If you skip this, the rest of the tour won't make sense.

### `.github/copilot-instructions.md` *(20.7 KB)*

The authoritative spec. Contains:

- **Functional requirements** FR-001 (step detection) … FR-007 (progress nav)
- **Non-functional requirements** NFR-001 (latency) … NFR-008 (prompt library externalization)
- **Coaching philosophy** — the agent is a *challenger and coach*, not a typer.
  This shapes every prompt and every UI affordance.

When in doubt during implementation, this file wins. Every PR should be
traceable back to an FR/NFR.

### `docs/wireframes.md` *(13 KB)*

The 6 approved task-pane screens:

1. **Slide-in-Focus** — step detected, completeness shown
2. **Coaching Q&A** — chat with the agent
3. **Draft Suggestion** — AI proposes content, user approves
4. **Draft Edit** — inline edit before insert
5. **Step Navigator** — D0–D8 progress
6. **Ambiguity Resolution** — low-confidence detection → user picks

Every screen maps to a section block in `App.tsx`. Pulling up a wireframe next
to `App.tsx` is the fastest way to orient.

---

## 5. The add-in (front end) — `addin/`

Walk top-down so partners see the user's mental model first.

### `addin/manifest.xml` *(3.7 KB)*

Office Add-in entry point. PowerPoint reads this to register the ribbon button
and load the task pane. Key things to point out:

- `<Id>19ea88aa-5811-4717-acf9-29240b6a2dc0</Id>` — fresh GUID (was a
  placeholder in earlier drafts).
- `<SourceLocation>` points at `taskpane.html` served by webpack-dev-server on
  `https://localhost:3000`. **The partner will repoint this for hosted environments.**
- Ribbon button: Home tab → **8D Assistant**.

### `addin/webpack.config.js` *(2.1 KB)*

Build config. Two things to call out:

- `webpack.DefinePlugin({ __API_BASE__: JSON.stringify(apiBase) })` — the
  backend URL is **injected at build time**, not read at runtime. Source of
  truth is `addin/.env` (gitignored; template in `addin/.env.example`), with
  shell env var `API_BASE` as override. Default: `http://localhost:8000`.
- `devServer.server.type: "https"` using `office-addin-dev-certs`. Office.js
  refuses non-HTTPS sources.

### `addin/src/taskpane/index.tsx` *(0.5 KB)*

12-line React bootstrap. Just renders `<App />` into the DOM once Office.js
signals ready.

### `addin/src/taskpane/App.tsx` *(25.7 KB)* **← spend the most time here**

Root component. ~660 lines, broken into clear sections:

**State** (top of file, ~lines 73–105):

```tsx
slideText, detection, completeness, messages, input, loading,
sessionId, slideLoading, parsedSlides, fileParsed,
stepOverride, candidates, showCandidates, selectedCandidate,
showNavigator, editingDraftIndex, editingDraftContent,
personaOverride, activePersona
```

Every screen in the wireframes maps to one piece of state.

**Network calls** (4 fetches, all to the backend):

- `parseFullFile()` → `POST /parse-file` — parse the whole PPTX once on open
- `analyzeSlide()` → `POST /analyze` + `POST /candidates`
- `sendMessage()` → `POST /chat`

That's the whole API surface from the UI's perspective.

**Render blocks** (in order of appearance in the JSX):

1. Header + Progress button (collapsible)
2. Step Navigator (Screen 5)
3. Slide Context Status
4. Ambiguity Resolution (Screen 6)
5. Step + Persona dropdowns (Screens 1–2) — **new in B1**
6. Conversation list with per-turn persona badge (Screens 3–4)
7. Chat input

**Behavior worth flagging:**

- `useEffect` returns the cleanup fn from `onSlideSelectionChanged` so
  PowerPoint event handlers don't leak when the pane unmounts.
- Drafts have full Insert / Edit / Discard / Save / Cancel state.
  `editingDraftIndex` is `null` when nothing is being edited; otherwise it's
  the index of the message whose draft is open.
- `personaOverride === null` means "let the backend pick by step";
  `activePersona.source` is one of `"auto" | "override" | "fallback"` and
  drives the badge color.

### `addin/src/utils/office.ts` *(7 KB)*

Thin wrappers around Office.js. The five exports map 1:1 to use cases:

| Export | Purpose |
|---|---|
| `getActiveSlideText()` | Read selected slide's text (shapes only) |
| `getCurrentSlideIndex()` | Which slide is selected? |
| `insertTextIntoSlide()` | Append text to the active slide |
| `onSlideSelectionChanged(cb)` | Subscribe to navigation; **returns a cleanup fn** |
| `getFileAsBase64()` | Whole-deck binary for backend parsing |

Office.js text extraction is shape-only; tables and grouped shapes need
server-side `python-pptx` parsing (see § 6 `pptx_parser.py`).

### `addin/package.json` *(1.2 KB)*

Standard React/TS toolchain. Dependencies of note:

- `@fluentui/react-components` — UI primitives (Button, Dropdown, etc.)
- `react-markdown` — renders the assistant's Markdown responses
- `dotenv` (dev) — read `addin/.env` in `webpack.config.js`

### `addin/tsconfig.json` *(0.5 KB)*

Strict TS, ES2020, JSX react. No surprises.

---

## 6. The backend — `backend/`

Same top-down ordering: route → orchestrator → behavior.

### `backend/api/main.py` *(13.4 KB)* **— the wiring**

FastAPI app + endpoints. Walk the partner through:

- **Lifespan** at the top: prompt library loads **before** orchestrator,
  fails fast on bad YAML. Foundry connection failure is **non-fatal** (falls
  back to local coaching).
- **Endpoints**:

  | Method | Path | Purpose |
  |---|---|---|
  | GET | `/health` | Liveness + agent connectivity |
  | POST | `/analyze` | Step detection + completeness for a slide |
  | POST | `/candidates` | Top-N candidate steps for ambiguity UI |
  | POST | `/chat` | Send a user turn, get coaching response |
  | POST | `/parse-file` | Server-side PPTX extraction (tables, groups) |
  | GET | `/admin/prompts` | Return current YAML + version |
  | PUT | `/admin/prompts` | Replace YAML (Bearer-token gated) |
  | POST | `/search` | **Stub** — returns empty; reserved for the partner |

- **`_require_admin_token()` Depends()** — three states:
  - admin API disabled → `404` (don't even acknowledge the route)
  - enabled, no header → `401`
  - enabled, wrong token → `403`
  - enabled, correct token → proceed

### `backend/api/models.py` *(5.6 KB)* **— the wire schema**

Pydantic request/response models. Walk through:

- `ChatRequest` — note `persona_override: Optional[str]` and
  `step_override: Optional[str]`
- `ChatResponse` — note `persona: PersonaInfo` and `prompt_version: str`
- `PersonaInfo` — `{ key, label, source }` where `source` is
  `Literal["auto","override","fallback"]`
- `HealthResponse` — `agent_connected`, `retrieval_available`

These are the **stable contract** the add-in is coded against. Changing them
breaks the front end.

### `backend/agent/orchestrator.py` *(7.6 KB)*

The Foundry adapter. The interesting path:

```python
def chat(message, slide_text, session_id, step_override, persona_override):
    rendered = get_rendered_prompt(step, persona_override)
    # → composes system_prompt + persona.style + step.guidance
    thread = client.threads.create()
    client.messages.create(thread.id, role="user", content=...)
    run = client.runs.create_and_poll(thread.id, agent_id=..., instructions=rendered.instructions)
    return { ..., "persona": rendered.persona.dict(), "prompt_version": rendered.prompt_version }
```

Mention:

- `AgentOrchestrator.is_initialized` is the truth source for `/health`'s
  `agent_connected` and `retrieval_available` fields.
- On `HttpResponseError` (e.g., tenant mismatch in dev), the route handler in
  `main.py` falls back to `local_coaching` and logs at WARNING level. Demo
  resilience.

### `backend/agent/local_coaching.py` *(16 KB)*

Deterministic heuristic engine used as a fallback (and for offline demos). It
**does not** call any LLM. Same input/output shape as `orchestrator.chat()`,
including the `persona` and `prompt_version` fields so the UI is consistent
either way. Read this if you want to understand the coaching tone without
spinning up Foundry.

### `backend/agent/step_detection.py` *(8.7 KB)*

The only piece with non-trivial logic — keyword + scoring algorithm that
classifies a slide as D0…D8 with a confidence score. Tests in
`test_step_detection.py` are the documentation. ~3 minutes is enough on the
call; the algorithm is intentionally simple so it can be tuned by reading
slides.

### `backend/agent/coaching.py` *(6.3 KB)*

Completeness scoring — element-presence heuristic per D-step ("does the slide
mention containment? a 5-why? a verification plan?"). Drives the progress bar.

### `backend/agent/pptx_parser.py` *(2.9 KB)*

`python-pptx` wrapper. Recursively pulls text from shapes, tables, and grouped
shapes — things Office.js can't see. Called by `POST /parse-file`.

### `backend/agent/session.py` *(4.3 KB)*

In-memory `dict[session_id, list[ChatTurn]]` with TTL. **This is your first
partner TODO** — replace with Redis or Cosmos. Interface is small; the swap is
mechanical.

### `backend/agent/config.py` *(4.4 KB)*

Environment loading. Three configs: `FoundryConfig`, `RetrievalConfig`,
`AdminConfig`. Notable behavior:

- Reads `.env` if present (`python-dotenv`)
- **Fail-fast**: if `ENABLE_ADMIN_API=true` and `PROMPT_ADMIN_TOKEN` is unset,
  `sys.exit(1)` at startup. We refuse to run with an unguarded admin route.

### `backend/agent/coaching.py`, `backend/agent/__init__.py` — utility scope; no surprises.

---

## 7. The behavior contract — `backend/prompts/`

**The headline feature.** Save this for last so the audience leaves with it.

### `backend/prompts/golden_prompts.yaml` *(11.4 KB)*

Open this on screen during the call. Five sections:

```yaml
version: "1.0"
system_prompt: |          # base instructions, every call
  You are the 8D Solution Agent…
personas:                  # 4 voices the agent can adopt
  interviewer: { label, description, style }
  analyst:     { … }
  verifier:    { … }
  coach:       { … }
default_persona_by_step:   # auto-pick when no override
  D0: interviewer
  D1: interviewer
  D2: analyst
  D3: analyst
  D4: analyst
  D5: verifier
  D6: verifier
  D7: coach
  D8: coach
steps:                     # D-step-specific guidance
  D0: { label, guidance }
  D1: { … }
  …
  D8: { … }
```

Pitch: **QE leaders edit this file — agent behavior changes — no
redeploy.** That's FR-003 + NFR-008 satisfied.

### `backend/agent/prompt_loader.py` *(14 KB)*

The validator + store. The four things to point out on the call:

1. **Pydantic with `extra="forbid"`** — typos in YAML keys are rejected at
   boot, not silently ignored.
2. **`@model_validator(mode="after")`** — enforces D0–D8 completeness and that
   every `default_persona_by_step` value references a real persona.
3. **`RLock`** around all store operations — no torn reads during a PUT.
4. **Atomic write order in `replace()`**:
   parse YAML → validate schema → `tempfile.mkstemp()` in same dir →
   `fsync()` → `os.replace()` atomic rename → reload in-memory.
   If validation fails, the file on disk is unchanged.

API surface:

- `PromptLibraryStore.get()` → current `PromptLibrary`
- `.render(step, persona_override=None)` → `RenderedPrompt`
- `.resolve_persona(step, override)` → `PersonaInfo`
- `.replace(yaml_text)` → atomic swap
- `get_prompt_store()` — lazy module-level singleton
- `reset_prompt_store_for_tests()` — test hook

### `backend/agent/prompts.py` *(2.2 KB)*

A 60-line **backwards-compat shim**. Anything that used to import
`SYSTEM_PROMPT`, `STEP_PROMPTS`, or `get_step_prompt(step)` still works via
module-level `__getattr__` that delegates to the loader. New code should call
`get_rendered_prompt(step, persona_override)` directly.

### `backend/prompts/__init__.py` *(0.4 KB)*

Package marker. The docstring documents the file's role as the
*authoritative behavior contract* — keep this in mind when refactoring.

---

## 8. Tests + ops

### `backend/tests/` — 22 tests, runs in 0.3s

```powershell
cd backend
pytest -v
```

| File | What it covers |
|---|---|
| `test_step_detection.py` | 8 tests on the D0–D8 keyword classifier |
| `test_prompt_loader.py` | 14 tests on YAML loading, validation, render, atomic write |

The negative tests in `test_prompt_loader.py` are worth flagging on the call —
they document exactly what the schema rejects (missing D-step, extra keys,
invalid persona reference, empty file, malformed YAML).

### Live ops checks

```powershell
# Liveness + Foundry status
curl http://localhost:8000/health

# Inspect current behavior contract
curl http://localhost:8000/admin/prompts

# Reject (admin disabled)
curl -X PUT http://localhost:8000/admin/prompts -H "Authorization: Bearer x" --data-binary @junk
# → 404
```

### Logging surface

All logs go through Python `logging`. Key loggers:

- `backend.api.main` — request entry/exit, lifespan events
- `backend.agent.orchestrator` — Foundry calls, persona+version per turn
- `backend.agent.prompt_loader` — library load/reload events
- `backend.agent.step_detection` — detection confidence per analyze

Set `LOG_LEVEL=DEBUG` to see prompt rendering details.

---

## 9. Handoff backlog — what the partner owns

| Priority | Item | Notes |
|---|---|---|
| P0 | Containerize backend | Dockerfile + `azure.yaml` for App Service or Container Apps |
| P0 | Persistent session store | Replace `backend/agent/session.py` dict with Redis or Cosmos |
| P0 | Auth on `/chat` and `/parse-file` | Currently open. Admin token only on `/admin/prompts` |
| P1 | Multi-worker prompt reload | PUT is in-process; production needs App Configuration or blob + watcher |
| P1 | `/search` wiring | Stub returns empty. Wire to Azure AI Search if Foundry IQ is replaced |
| P1 | Add-in host migration | Move from webpack-dev-server to Azure Static Web Apps or App Service |
| P2 | Telemetry | Wire Application Insights (Python OpenTelemetry SDK + Office.js Sentry/AI bridge) |
| P2 | CI/CD | GitHub Actions for both apps; manifest validation in PR checks |
| P2 | E2E tests | Playwright for the add-in; pytest+httpx for backend integration |
| Done | All FR-001…FR-007 | See `.github/copilot-instructions.md` |
| Done | Golden Prompt Library (FR-003 + NFR-008) | This PoC's headline feature |
| Done | AI persona switching (FR-002) | UI dropdown + per-turn badge |
| Done | Repo hygiene, dead code removal, correctness fixes | Ongoing |

---

## 10. File index (quick reference)

### Spec / docs

| File | Size | Purpose |
|---|---|---|
| `README.md` | 6 KB | Top-level orientation + run instructions |
| `.github/copilot-instructions.md` | ~21 KB | Authoritative spec (FRs, NFRs, philosophy) |
| `docs/architecture.md` | ~23 KB | System diagrams, request flow, trust boundaries |
| `docs/wireframes.md` | 13 KB | Approved task-pane screens |
| `docs/codebase-walkthrough.md` | this file | File-by-file tour |

### Add-in

| File | Size | Purpose |
|---|---|---|
| `addin/manifest.xml` | 3.7 KB | Office Add-in registration |
| `addin/webpack.config.js` | 2.1 KB | Build + dev server + `__API_BASE__` injection |
| `addin/package.json` | 1.2 KB | Dependencies + scripts |
| `addin/tsconfig.json` | 0.5 KB | TypeScript config |
| `addin/src/taskpane/index.tsx` | 0.5 KB | React bootstrap |
| `addin/src/taskpane/App.tsx` | 25.7 KB | Root component — all 6 screens |
| `addin/src/utils/office.ts` | 7 KB | Office.js wrappers |
| `addin/.env.example` | — | Build-time `API_BASE` template |

### Backend — API layer

| File | Size | Purpose |
|---|---|---|
| `backend/api/main.py` | 13.4 KB | FastAPI app, lifespan, all routes |
| `backend/api/models.py` | 5.6 KB | Pydantic request/response schemas |

### Backend — agent layer

| File | Size | Purpose |
|---|---|---|
| `backend/agent/orchestrator.py` | 7.6 KB | Azure AI Foundry adapter |
| `backend/agent/local_coaching.py` | 16 KB | Deterministic fallback engine |
| `backend/agent/step_detection.py` | 8.7 KB | D0–D8 keyword classifier |
| `backend/agent/coaching.py` | 6.3 KB | Completeness scoring (progress bar) |
| `backend/agent/pptx_parser.py` | 2.9 KB | python-pptx text extraction |
| `backend/agent/session.py` | 4.3 KB | In-memory session store (replace with Redis) |
| `backend/agent/config.py` | 4.4 KB | Env-var loading + fail-fast checks |
| `backend/agent/prompt_loader.py` | 14 KB | YAML validator + thread-safe store |
| `backend/agent/prompts.py` | 2.2 KB | Backwards-compat shim |

### Backend — behavior contract

| File | Size | Purpose |
|---|---|---|
| `backend/prompts/golden_prompts.yaml` | 11.4 KB | **The agent's behavior — edit-without-code** |
| `backend/prompts/__init__.py` | 0.4 KB | Package marker + docstring |

### Backend — tests

| File | Size | Purpose |
|---|---|---|
| `backend/tests/test_step_detection.py` | 3.4 KB | 8 tests on the classifier |
| `backend/tests/test_prompt_loader.py` | 7.7 KB | 14 tests on YAML loading + validation |
| `backend/tests/__init__.py` | 3.4 KB | Test package init |

---

## 11. Glossary

| Term | Meaning |
|---|---|
| **8D** | Eight Disciplines — Ford-originated structured problem-solving methodology |
| **D0–D8** | The nine steps of 8D (D0 = Emergency Response Action) |
| **Foundry** | Azure AI Foundry, formerly AI Studio — the LLM hosting platform |
| **Foundry IQ** | The Foundry-managed RAG / knowledge layer |
| **Persona** | One of `interviewer`, `analyst`, `verifier`, `coach` — agent voice |
| **Step override** | User-specified D-step that wins over auto-detection |
| **Persona override** | User-specified persona that wins over `default_persona_by_step` |
| **Golden Prompt Library** | The YAML file in `backend/prompts/golden_prompts.yaml` |
| **Local coaching** | The deterministic heuristic fallback when Foundry is unreachable |
| **HoK** | "Hands on Keyboard" — Microsoft internal sales activity tracking; unrelated to this codebase |

---

**Questions, gaps, or things that confused you on first read?** Open an issue
so we can tighten this doc before the next handoff.
