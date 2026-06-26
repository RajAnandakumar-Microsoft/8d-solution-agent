# 8D Solution Agent

A PowerPoint-embedded AI coaching agent for the 8D problem-solving methodology, built on Azure AI Foundry.

> [!IMPORTANT]
> **Proof of concept — not for production use.** This is an experimental PoC
> shared for evaluation and collaboration. It is provided **as-is, without
> warranty or support**, and has **not** been hardened for production (no SLAs,
> scale, or security guarantees). It is **not an official Microsoft product**
> and is not endorsed by or affiliated with Microsoft. Any trademarks are the
> property of their respective owners.

## Overview

The 8D Solution Agent guides quality engineers through the Eight Disciplines (D0–D8) of structured problem solving. It operates as a **challenger and coach** within a PowerPoint task pane — asking probing questions, surfacing gaps, and suggesting structured guidance while keeping the human in control.

## Architecture

```
PowerPoint Add-in (Office.js / React + TypeScript)
    │ HTTPS + OAuth 2.0
FastAPI Backend (Python 3.10+)
    │ Azure AI Foundry SDK
Agent Orchestration (Responses API)
    │ Tool calls
┌───────────────────────────────┐
│  Azure AI Search (RAG)        │  ← Hybrid search (keyword + vector)
│  SharePoint (Graph API)       │  ← Historical 8D decks, DFMEA/PFMEA
└───────────────────────────────┘
```

## Project Structure

```
8D/
├── .github/copilot-instructions.md   # Development rules and standards
├── docs/wireframes.md                # Approved UX wireframes
├── backend/                          # Python backend (FastAPI + Agent)
│   ├── agent/                        # Agent orchestration and coaching
│   ├── api/                          # FastAPI routes and models
│   ├── prompts/                      # Golden Prompt Library (YAML)
│   └── tests/                        # Backend test suite
├── addin/                            # PowerPoint Office Add-in
│   ├── src/                          # React + TypeScript source
│   ├── .env.example                  # Build-time API_BASE for the add-in
│   └── manifest.xml                  # Office Add-in manifest
├── .env.example                      # Environment variable template
└── ruff.toml                         # Python linting configuration
```

## Quick Start

### Prerequisites

- Python 3.10+
- Node.js 18+ (for Office Add-in)
- Azure CLI (`az login`)
- An Azure AI Foundry project **with a deployed 8D agent** (provision it first — see the cloud setup package)

### Plug-and-play (recommended)

A cross-platform bootstrapper handles the whole local bring-up. From the repo root:

```bash
# 1. Fill in your Azure values (Foundry endpoint + agent ID, etc.)
cp .env.example .env        # then edit .env

# 2. One-time: preflight + build the local runtime (venv, deps, dev certs)
python scripts/poc.py setup

# 3. Confirm you're actually reaching YOUR Foundry agent
python scripts/poc.py check

# 4. Run the backend + add-in dev server
python scripts/poc.py start
```

`check` is the key step: the backend silently falls back to offline local
coaching if it can't reach Foundry, so `check` makes a real `get_agent` call
against your project to confirm you'll hit YOUR cloud agent before you demo.
See [`scripts/README.md`](scripts/README.md) for details.

### Manual setup (alternative)

```bash
# Backend — run from the repo root so `backend` is importable
python -m venv backend/.venv
backend/.venv/Scripts/activate        # Windows (use source backend/.venv/bin/activate on macOS/Linux)
pip install -r backend/requirements.txt
cp .env.example .env                   # edit with your configuration
uvicorn backend.api.main:app --reload  # from repo root, not from backend/

# Add-in (separate terminal)
cd addin
npm install
npm run dev
```

Then sideload the add-in in PowerPoint using the manifest.

## Golden Prompt Library (FR-003)

All agent behavior — system prompt, AI personas, and per-step coaching guidance —
lives in [`backend/prompts/golden_prompts.yaml`](backend/prompts/golden_prompts.yaml).
This file is the **authoritative behavior contract** and is designed to be edited
by QE leaders without touching code.

Schema (see file header for full details):

- `version` — semver-ish string surfaced to clients (`prompt_version` in chat responses).
- `system_prompt` — base instructions concatenated into every agent call.
- `personas` — map of persona key (`interviewer` / `analyst` / `verifier` / `coach`)
  to `{ label, description, style }`.
- `default_persona_by_step` — D0–D8 mapping picked automatically when the user
  does not select an override.
- `steps` — D0–D8 entries with `{ label, guidance }`.

The library is loaded once at app startup. A malformed YAML fails the boot fast.

### AI Persona Switching (FR-002)

Each `/chat` request may include a `persona_override` (one of the keys above).
The response always includes the resolved persona:

```json
{
  "persona": { "key": "analyst", "label": "Analyst", "source": "auto" },
  "prompt_version": "1.0"
}
```

`source` is one of `auto` (chosen via `default_persona_by_step`), `override`
(user picked from the dropdown), or `fallback` (step was unknown). The add-in
shows the active persona as a badge in the header and on each assistant turn.

### Admin API (optional)

The backend exposes optional endpoints to read and replace the YAML at runtime
so QE leaders can iterate without redeploying:

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET    | `/admin/prompts` | none | Returns version + raw YAML |
| PUT    | `/admin/prompts` | Bearer token | Atomically validates and replaces the library |

To enable, set both env vars **before** starting the backend:

```bash
ENABLE_ADMIN_API=true
PROMPT_ADMIN_TOKEN=<long-random-string>
```

If `ENABLE_ADMIN_API=true` is set without a token, the backend refuses to start
(fail-fast on misconfiguration).

PUT example:

```bash
curl -X PUT http://localhost:8000/admin/prompts \
  -H "Authorization: Bearer $PROMPT_ADMIN_TOKEN" \
  --data-binary @backend/prompts/golden_prompts.yaml
```

**Production note:** PUT-reload is in-process; in a multi-worker
deployment, each worker reloads independently. For multi-worker hot updates,
move the YAML to shared config storage (e.g., Azure App Configuration or a
blob) and poll/watch.

## Add-in build-time configuration

The add-in's backend URL is injected at build time via webpack `DefinePlugin`.
Default is `http://localhost:8000`. Override either via:

- `addin/.env` with `API_BASE=https://your-host` (see `addin/.env.example`), or
- the `API_BASE` shell env var when running `npm run build` / `npm run dev`.

## Key Documents

| Document | Purpose |
|----------|---------|
| [Copilot Instructions](.github/copilot-instructions.md) | Development rules, requirements, and architecture |
| [Codebase Walkthrough](docs/codebase-walkthrough.md) | Partner-facing file-by-file tour + deep-dive agenda |
| [UX Wireframes](docs/wireframes.md) | Approved task pane screens |
| [Golden Prompt Library](backend/prompts/golden_prompts.yaml) | Authoritative agent behavior (system / personas / step guidance) |

## License

Released under the [MIT License](LICENSE).
