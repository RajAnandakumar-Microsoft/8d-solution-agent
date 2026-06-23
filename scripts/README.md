# `scripts/` — PoC tooling

## `poc.py` — plug-and-play local bootstrapper

Stands up the **local** runtime — the FastAPI backend and the PowerPoint
add-in dev server — on your own machine, wired to **your** Azure AI Foundry
agent via your `.env`. The compute runs locally; inference happens in your
Azure tenant.

It uses **only the Python standard library**, so you can run it before any
project dependencies are installed.

### Prerequisite

A Foundry agent must already exist, and its endpoint + agent ID must be in
`.env` at the repo root. Provision it first with the cloud setup package, then
come back here.

### Commands

| Command | What it does |
|---------|--------------|
| `python scripts/poc.py setup` | Preflight (Python/Node/npm/az) → create `backend/.venv` → `pip install` → `npm install` → install Office HTTPS dev certs. Run once. |
| `python scripts/poc.py check` | Validate `.env`, then make a **real `get_agent` call** against your Foundry project to confirm the agent is genuinely reachable. Exit code is non-zero if it isn't. |
| `python scripts/poc.py start` | Run the backend (`:8000`) + add-in dev server (`:3000`), verify connectivity, and print sideload instructions. `Ctrl+C` stops both. |

### Options

```
setup  --skip-certs            Skip the Office dev-cert install
start  --backend-port N        Backend port (default 8000)
       --addin-port N          Add-in dev-server port (default 3000)
       --timeout S             Seconds to wait for backend health (default 40)
       --reload                Enable uvicorn auto-reload
       --no-addin              Start only the backend
check  --backend-port N / --timeout S
```

### Why `check` matters

The backend is designed to **degrade gracefully**: if it can't reach Foundry
(not logged in, missing RBAC, wrong endpoint/agent ID), `/chat` silently falls
back to an offline local-coaching responder. That's great for resilience, but
it means a misconfigured environment can *look* like it's working while never
touching your cloud agent. `check` makes the distinction explicit by making a
real `get_agent` call against your project — a well-formed-but-wrong endpoint
that the backend's lazy client init would accept will correctly fail here.

### Typical first run

```bash
cp .env.example .env     # then edit with your Foundry endpoint + agent ID
az login
python scripts/poc.py setup
python scripts/poc.py check     # expect: "Foundry agent connected"
python scripts/poc.py start
```
