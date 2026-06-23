#!/usr/bin/env python3
"""Plug-and-play bootstrapper for the 8D Solution Agent PoC.

Cross-platform (Windows / macOS / Linux). Stands up the *local* runtime —
the FastAPI backend and the PowerPoint add-in dev server — on the partner's
own machine, wired to *their* Azure AI Foundry agent via their ``.env`` file.

The compute runs locally; inference happens in the partner's Azure tenant.

This module deliberately uses **only the Python standard library** because it
runs before any project dependencies are installed (chicken-and-egg: it is the
thing that creates the venv and installs them).

Prerequisite: a Foundry agent must already exist and its endpoint + agent ID
must be filled into ``.env`` (provision it first with the cloud setup package).

Commands
--------
    python scripts/poc.py setup    One-time: preflight + build local runtime
    python scripts/poc.py start    Run backend + add-in, verify cloud agent
    python scripts/poc.py check    Validate config + confirm agent connectivity

Run ``python scripts/poc.py --help`` for options.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

# ── Paths ───────────────────────────────────────────────────────────
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
BACKEND_DIR = REPO_ROOT / "backend"
ADDIN_DIR = REPO_ROOT / "addin"
ENV_FILE = REPO_ROOT / ".env"
ENV_EXAMPLE = REPO_ROOT / ".env.example"
VENV_DIR = BACKEND_DIR / ".venv"
MANIFEST = ADDIN_DIR / "manifest.xml"

# ── Constants ───────────────────────────────────────────────────────
DEFAULT_BACKEND_PORT = 8000
DEFAULT_ADDIN_PORT = 3000
MIN_PYTHON = (3, 10)
MIN_NODE_MAJOR = 18
REQUIRED_ENV = ("AZURE_AIPROJECT_ENDPOINT", "AZURE_AGENT_ID")
RECOMMENDED_ENV = ("AZURE_SUBSCRIPTION_ID", "AZURE_LOCATION")

# Inline script run by the venv Python to truly verify agent reachability.
# It makes a real ``get_agent`` call, so it catches wrong endpoints, missing
# RBAC, and bad agent IDs that the backend's lazy client init would not.
_PROBE_SNIPPET = """
import os
import sys

from azure.ai.agents import AgentsClient
from azure.identity import DefaultAzureCredential

endpoint = os.environ["PROBE_ENDPOINT"]
agent_id = os.environ["PROBE_AGENT_ID"]
try:
    client = AgentsClient(endpoint=endpoint, credential=DefaultAzureCredential())
    agent = client.get_agent(agent_id)
    label = getattr(agent, "name", None) or getattr(agent, "id", "agent")
    print("PROBE_OK:" + str(label))
except Exception as exc:  # noqa: BLE001
    print("PROBE_FAIL:" + type(exc).__name__ + ": " + str(exc)[:300], file=sys.stderr)
    sys.exit(1)
"""

# ── Terminal output (ASCII-safe, optional color) ────────────────────
_RESET, _BOLD, _DIM = "\033[0m", "\033[1m", "\033[2m"
_RED, _GREEN, _YELLOW, _CYAN = "\033[31m", "\033[32m", "\033[33m", "\033[36m"


def _enable_windows_ansi() -> bool:
    """Enable ANSI escape processing on the Windows console if possible."""
    if os.name != "nt":
        return True
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        # STD_OUTPUT_HANDLE = -11; enable VT processing (mode bits 0x0007).
        kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
        return True
    except Exception:
        return False


_USE_COLOR = sys.stdout.isatty() and _enable_windows_ansi()


def _c(text: str, code: str) -> str:
    """Wrap ``text`` in an ANSI color code when the terminal supports it."""
    return f"{code}{text}{_RESET}" if _USE_COLOR else text


def say(msg: str = "") -> None:
    """Print a plain informational line."""
    print(msg)


def ok(msg: str) -> None:
    """Print a success line."""
    print(f"{_c('[ok]', _GREEN)} {msg}")


def warn(msg: str) -> None:
    """Print a warning line."""
    print(f"{_c('[warn]', _YELLOW)} {msg}")


def fail(msg: str) -> None:
    """Print an error line to stderr."""
    print(f"{_c('[fail]', _RED)} {msg}", file=sys.stderr)


def step(msg: str) -> None:
    """Print a section header."""
    print(f"\n{_c('==>', _CYAN)} {_c(msg, _BOLD)}")


# ── Subprocess helpers ──────────────────────────────────────────────


def _which(name: str) -> str | None:
    """Resolve an executable, returning its full path or ``None``."""
    return shutil.which(name)


def _resolve(cmd: list[str]) -> list[str]:
    """Resolve ``cmd[0]`` to a full path.

    Required on Windows, where ``npm``/``npx``/``az`` are ``.cmd`` shims that
    ``subprocess`` cannot launch by bare name (it does not search PATHEXT).
    """
    exe = cmd[0]
    if os.path.isabs(exe) or os.sep in exe or (os.altsep and os.altsep in exe):
        return cmd
    return [_which(exe) or exe, *cmd[1:]]


def _capture(cmd: list[str]) -> tuple[int, str]:
    """Run a command and capture combined stdout/stderr.

    Returns ``(returncode, output)``; returncode 127 means not found.
    """
    try:
        proc = subprocess.run(_resolve(cmd), capture_output=True, text=True)
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except (FileNotFoundError, OSError):
        return 127, ""


def _run(cmd: list[str], cwd: Path | None = None) -> int:
    """Run a command with inherited stdio and return its exit code."""
    printable = " ".join(cmd)
    print(_c(f"    $ {printable}", _DIM))
    try:
        return subprocess.run(_resolve(cmd), cwd=str(cwd) if cwd else None).returncode
    except (FileNotFoundError, OSError):
        fail(f"Command not found: {cmd[0]}")
        return 127


def _venv_python() -> Path:
    """Return the path to the venv's Python interpreter."""
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


# ── Long-lived process management (clean Ctrl+C across platforms) ────


def _spawn(cmd: list[str], cwd: Path) -> subprocess.Popen[bytes]:
    """Start a long-lived child in its own process group."""
    resolved = _resolve(cmd)
    print(_c(f"    $ {' '.join(cmd)}  (cwd: {cwd})", _DIM))
    kwargs: dict[str, object] = {"cwd": str(cwd)}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(resolved, **kwargs)  # type: ignore[arg-type]


def _stop(proc: subprocess.Popen[bytes] | None) -> None:
    """Terminate a child process group started by :func:`_spawn`."""
    if proc is None or proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            proc.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        pass
    try:
        proc.wait(timeout=10)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _probe_health(port: int, timeout: float) -> dict | None:
    """Poll ``/health`` until it responds 200 or ``timeout`` elapses."""
    url = f"http://127.0.0.1:{port}/health"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as resp:
                if resp.status == 200:
                    return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, ConnectionError, OSError):
            time.sleep(1.0)
    return None


def _probe_agent(env: dict[str, str], timeout: float) -> tuple[bool, str]:
    """Make a real ``get_agent`` call via the venv Python.

    Returns ``(reachable, detail)``. Unlike ``/health`` — which only reflects
    whether the client object was constructed — this actually hits the Foundry
    service, so it distinguishes a genuinely reachable agent from a
    well-formed-but-wrong endpoint, missing RBAC, or a bad agent ID.
    """
    py = _venv_python()
    if not py.exists():
        return False, "backend venv not found — run `setup` first"
    proc_env = os.environ.copy()
    proc_env["PROBE_ENDPOINT"] = env.get("AZURE_AIPROJECT_ENDPOINT", "")
    proc_env["PROBE_AGENT_ID"] = env.get("AZURE_AGENT_ID", "")
    try:
        proc = subprocess.run(
            [str(py), "-c", _PROBE_SNIPPET],
            capture_output=True,
            text=True,
            env=proc_env,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return False, f"agent probe timed out after {timeout:.0f}s"
    combined = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode == 0 and "PROBE_OK:" in combined:
        return True, combined.split("PROBE_OK:", 1)[1].strip()
    if "PROBE_FAIL:" in combined:
        return False, combined.split("PROBE_FAIL:", 1)[1].strip().splitlines()[0]
    tail = combined.strip().splitlines()
    return False, (tail[-1] if tail else "unknown error")


# ── Preflight checks ────────────────────────────────────────────────


def _check_python() -> bool:
    """Verify the running interpreter meets the minimum version."""
    if sys.version_info >= MIN_PYTHON:
        ok(f"Python {sys.version_info.major}.{sys.version_info.minor}")
        return True
    need = f"{MIN_PYTHON[0]}.{MIN_PYTHON[1]}"
    fail(f"Python {need}+ required (found {sys.version.split()[0]})")
    return False


def _check_node() -> bool:
    """Verify Node.js is present and meets the minimum major version."""
    if _which("node") is None:
        fail("Node.js not found — install Node 18+ (https://nodejs.org)")
        return False
    _, out = _capture(["node", "--version"])
    raw = out.strip().lstrip("v")
    try:
        major = int(raw.split(".")[0])
    except (ValueError, IndexError):
        warn(f"Could not parse Node version: {out.strip()!r}")
        return True
    if major >= MIN_NODE_MAJOR:
        ok(f"Node.js {out.strip()}")
        return True
    fail(f"Node {MIN_NODE_MAJOR}+ required (found {out.strip()})")
    return False


def _check_npm() -> bool:
    """Verify npm is available."""
    if _which("npm") is None:
        fail("npm not found — it ships with Node.js")
        return False
    _, out = _capture(["npm", "--version"])
    ok(f"npm {out.strip()}")
    return True


def _check_az(require_login: bool) -> bool:
    """Verify the Azure CLI is installed and (optionally) logged in."""
    if _which("az") is None:
        msg = "Azure CLI not found — install it and run `az login`"
        if require_login:
            fail(msg)
            return False
        warn(msg + " (needed before `start`)")
        return True
    ok("Azure CLI installed")
    rc, _ = _capture(["az", "account", "show"])
    if rc == 0:
        ok("Azure CLI logged in (`az account show`)")
        return True
    msg = "Not logged in — run `az login` (the agent uses DefaultAzureCredential)"
    if require_login:
        fail(msg)
        return False
    warn(msg)
    return True


def run_preflight(require_login: bool) -> bool:
    """Run all environment preflight checks. Returns True if all pass."""
    step("Preflight checks")
    results = [
        _check_python(),
        _check_node(),
        _check_npm(),
        _check_az(require_login),
    ]
    return all(results)


# ── .env handling ───────────────────────────────────────────────────


def _parse_env(path: Path) -> dict[str, str]:
    """Parse a ``KEY=VALUE`` ``.env`` file into a dict (comments ignored)."""
    data: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        data[key.strip()] = value.strip()
    return data


def _is_placeholder(value: str) -> bool:
    """Return True if a value is empty or an obvious example placeholder."""
    v = value.strip()
    if not v:
        return True
    low = v.lower()
    return low.startswith("your-") or "<" in v or low in {"changeme", "todo"}


def validate_env() -> tuple[list[str], list[str]]:
    """Validate ``.env``. Returns ``(errors, warnings)``."""
    if not ENV_FILE.exists():
        return ([f"No .env found at {ENV_FILE}. Run `setup` or copy .env.example."], [])

    env = _parse_env(ENV_FILE)
    errors: list[str] = []
    warnings: list[str] = []

    for key in REQUIRED_ENV:
        if _is_placeholder(env.get(key, "")):
            errors.append(f"{key} is missing or still a placeholder in .env")
    for key in RECOMMENDED_ENV:
        if _is_placeholder(env.get(key, "")):
            warnings.append(f"{key} is not set (recommended)")
    if _is_placeholder(env.get("AZURE_SEARCH_ENDPOINT", "")):
        warnings.append(
            "AZURE_SEARCH_ENDPOINT not set — local /search stub disabled "
            "(RAG via Foundry IQ still works server-side)"
        )
    return errors, warnings


def ensure_env_file() -> bool:
    """Ensure a ``.env`` exists, seeding from the example if needed.

    Returns True if the file already existed, False if it was just created
    (meaning the user still needs to fill it in).
    """
    if ENV_FILE.exists():
        return True
    if ENV_EXAMPLE.exists():
        shutil.copyfile(ENV_EXAMPLE, ENV_FILE)
        warn(f"Created {ENV_FILE} from .env.example — fill in your Azure values.")
    else:
        warn(f"No .env or .env.example found at {REPO_ROOT}.")
    return False


def _report_env(errors: list[str], warnings: list[str]) -> None:
    """Print env validation findings."""
    for w in warnings:
        warn(w)
    for e in errors:
        fail(e)
    if not errors and not warnings:
        ok(".env looks complete")
    elif not errors:
        ok("required .env values present")


# ── Commands ────────────────────────────────────────────────────────


def cmd_setup(args: argparse.Namespace) -> int:
    """One-time setup: preflight + build the local runtime."""
    if not run_preflight(require_login=False):
        fail("Preflight failed. Resolve the issues above and re-run `setup`.")
        return 1

    step("Configuration (.env)")
    existed = ensure_env_file()
    if existed:
        errors, warnings = validate_env()
        _report_env(errors, warnings)

    step("Backend: Python virtual environment")
    if VENV_DIR.exists():
        ok(f"venv already exists at {VENV_DIR}")
    else:
        if _run([sys.executable, "-m", "venv", str(VENV_DIR)]) != 0:
            fail("Failed to create virtual environment.")
            return 1
        ok(f"Created venv at {VENV_DIR}")

    py = _venv_python()
    step("Backend: install dependencies")
    _run([str(py), "-m", "pip", "install", "--upgrade", "pip"])
    if (
        _run(
            [
                str(py),
                "-m",
                "pip",
                "install",
                "-r",
                str(BACKEND_DIR / "requirements.txt"),
            ]
        )
        != 0
    ):
        fail("pip install failed.")
        return 1
    ok("Backend dependencies installed")

    step("Add-in: install npm packages")
    npm = _which("npm")
    if npm is None:
        fail("npm not found.")
        return 1
    if _run([npm, "install"], cwd=ADDIN_DIR) != 0:
        fail("npm install failed.")
        return 1
    ok("Add-in dependencies installed")

    if not args.skip_certs:
        step("Add-in: install Office HTTPS dev certificates")
        npx = _which("npx") or "npx"
        rc = _run([npx, "office-addin-dev-certs", "install"], cwd=ADDIN_DIR)
        if rc != 0:
            warn(
                "Dev cert install did not complete. The add-in dev server needs "
                "trusted HTTPS on localhost:3000. Re-run manually:\n"
                "    npx office-addin-dev-certs install"
            )
        else:
            ok("Dev certificates installed")

    step("Setup complete")
    say("Next steps:")
    say(f"  1. Make sure {_c('.env', _BOLD)} has your Foundry endpoint + agent ID")
    say(f"  2. {_c('az login', _BOLD)} (if you have not already)")
    say(
        f"  3. {_c('python scripts/poc.py check', _BOLD)}  "
        "# confirm the cloud agent is reachable"
    )
    say(f"  4. {_c('python scripts/poc.py start', _BOLD)}  # run it")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    """Validate configuration and confirm the Foundry agent is reachable."""
    if not run_preflight(require_login=True):
        return 1

    step("Configuration (.env)")
    errors, warnings = validate_env()
    _report_env(errors, warnings)
    if errors:
        return 1

    if not VENV_DIR.exists():
        fail("No backend venv found. Run `python scripts/poc.py setup` first.")
        return 1

    step("Connectivity: calling get_agent on your Foundry project")
    reachable, detail = _probe_agent(_parse_env(ENV_FILE), timeout=args.timeout)
    if reachable:
        ok(f"Reached your Foundry agent ({detail}).")
        ok("You will interact with YOUR cloud agent — not the local fallback.")
        return 0
    fail(
        "Could not reach your Foundry agent:\n"
        f"    {detail}\n"
        "    Without this, the app silently uses the offline local-coaching\n"
        "    fallback. Check: `az login`, RBAC on the Foundry project, and that\n"
        "    AZURE_AIPROJECT_ENDPOINT / AZURE_AGENT_ID in .env are correct."
    )
    return 2


def _print_sideload_help(addin_port: int) -> None:
    """Print OS-aware instructions for sideloading the add-in."""
    step("Sideload the add-in into PowerPoint")
    url = f"https://localhost:{addin_port}/taskpane.html"
    say(f"Add-in served at {_c(url, _BOLD)}")
    say(f"Manifest: {_c(str(MANIFEST), _BOLD)}")
    say("")
    if os.name == "nt":
        say("Windows (desktop PowerPoint):")
        say("  - Easiest: from a second terminal run")
        say(_c("      npx office-addin-debugging start addin/manifest.xml", _DIM))
        say("  - Or sideload manually via a shared folder + Trust Center:")
        say(
            "    https://learn.microsoft.com/office/dev/add-ins/testing/"
            "create-a-network-shared-folder-catalog-for-task-pane-and-content-add-ins"
        )
    else:
        say("macOS (desktop PowerPoint):")
        say("  - Easiest: from a second terminal run")
        say(_c("      npx office-addin-debugging start addin/manifest.xml", _DIM))
        say("  - Or copy the manifest to the Office wef folder:")
        say("    ~/Library/Containers/com.microsoft.Powerpoint/Data/Documents/wef")
    say("")
    say("Then in PowerPoint: Home ribbon -> 8D Assistant -> Open 8D Assistant.")


def cmd_start(args: argparse.Namespace) -> int:
    """Run the backend + add-in dev server and verify agent connectivity."""
    # Fast assertions that setup has run.
    if not VENV_DIR.exists():
        fail("No backend venv. Run `python scripts/poc.py setup` first.")
        return 1
    if not (ADDIN_DIR / "node_modules").exists() and not args.no_addin:
        fail("Add-in deps missing. Run `python scripts/poc.py setup` first.")
        return 1

    step("Configuration (.env)")
    errors, warnings = validate_env()
    _report_env(errors, warnings)
    if errors:
        return 1

    step("Connectivity: verifying your Foundry agent")
    reachable, detail = _probe_agent(_parse_env(ENV_FILE), timeout=args.timeout)
    if reachable:
        ok(f"Reached your Foundry agent ({detail}) — using YOUR cloud agent.")
    else:
        warn(
            "Foundry agent NOT reachable — the app will run on the OFFLINE "
            "local-coaching fallback.\n"
            f"    Reason: {detail}\n"
            "    Fix with `az login` / correct .env, then run "
            "`python scripts/poc.py check`."
        )

    backend: subprocess.Popen[bytes] | None = None
    addin: subprocess.Popen[bytes] | None = None
    try:
        step("Starting backend (FastAPI / uvicorn)")
        backend_cmd = [
            str(_venv_python()),
            "-m",
            "uvicorn",
            "backend.api.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(args.backend_port),
        ]
        if args.reload:
            backend_cmd.append("--reload")
        backend = _spawn(backend_cmd, cwd=REPO_ROOT)

        if _probe_health(args.backend_port, timeout=args.timeout) is None:
            fail(f"Backend did not respond on :{args.backend_port}.")
            return 2
        ok(f"Backend ready on http://127.0.0.1:{args.backend_port}")

        if not args.no_addin:
            step("Starting add-in dev server (webpack)")
            npm = _which("npm")
            if npm is None:
                fail("npm not found.")
                return 1
            addin = _spawn([npm, "run", "dev"], cwd=ADDIN_DIR)
            _print_sideload_help(args.addin_port)

        step("Running — press Ctrl+C to stop")
        say(f"Backend:  http://127.0.0.1:{args.backend_port}  (health, /chat, ...)")
        if not args.no_addin:
            say(f"Add-in:   https://localhost:{args.addin_port}")

        while True:
            if backend.poll() is not None:
                fail("Backend process exited.")
                break
            if addin is not None and addin.poll() is not None:
                fail("Add-in dev server exited.")
                break
            time.sleep(0.5)
    except KeyboardInterrupt:
        say("\nShutting down...")
    finally:
        _stop(addin)
        _stop(backend)
        ok("Stopped.")
    return 0


# ── CLI ─────────────────────────────────────────────────────────────


def build_parser() -> argparse.ArgumentParser:
    """Construct the argparse CLI."""
    parser = argparse.ArgumentParser(
        prog="poc.py",
        description="Plug-and-play local bootstrapper for the 8D Solution Agent PoC.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_setup = sub.add_parser("setup", help="One-time: preflight + build runtime")
    p_setup.add_argument(
        "--skip-certs",
        action="store_true",
        help="Skip Office HTTPS dev-cert install",
    )
    p_setup.set_defaults(func=cmd_setup)

    p_start = sub.add_parser("start", help="Run backend + add-in dev server")
    p_start.add_argument("--backend-port", type=int, default=DEFAULT_BACKEND_PORT)
    p_start.add_argument("--addin-port", type=int, default=DEFAULT_ADDIN_PORT)
    p_start.add_argument(
        "--timeout", type=float, default=40.0, help="Seconds to wait for backend health"
    )
    p_start.add_argument(
        "--reload", action="store_true", help="Enable uvicorn auto-reload"
    )
    p_start.add_argument(
        "--no-addin", action="store_true", help="Start only the backend"
    )
    p_start.set_defaults(func=cmd_start)

    p_check = sub.add_parser("check", help="Validate config + agent connectivity")
    p_check.add_argument("--backend-port", type=int, default=DEFAULT_BACKEND_PORT)
    p_check.add_argument("--timeout", type=float, default=40.0)
    p_check.set_defaults(func=cmd_check)

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        say("\nInterrupted.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
