from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "logs"
BACKEND_LOG = LOG_DIR / "backend_latest.log"
LAUNCHER_LOG = LOG_DIR / "launcher_latest.log"
SERVER = ROOT / "backend" / "server.py"
DEFAULT_PORT = 8765


def stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log(message: str) -> None:
    line = f"[{stamp()}] {message}"
    print(line, flush=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with LAUNCHER_LOG.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def url(port: int, path: str = "/api/ping") -> str:
    return f"http://127.0.0.1:{port}{path}"


def get_json(target: str, timeout: float = 1.5) -> dict | None:
    try:
        with urllib.request.urlopen(target, timeout=timeout) as response:
            if response.status != 200:
                return None
            payload = response.read().decode("utf-8", errors="replace")
            return json.loads(payload)
    except (OSError, urllib.error.URLError, json.JSONDecodeError):
        return None


def port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def dependency_status() -> list[str]:
    checks = []
    for module in ("PIL", "pywinauto"):
        try:
            __import__(module)
            checks.append(f"{module}: ok")
        except Exception as exc:  # pragma: no cover - depends on local Windows env
            checks.append(f"{module}: missing ({type(exc).__name__})")
    return checks


def start_backend(port: int) -> subprocess.Popen:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["AI_QUANT_AGENT_PORT"] = str(port)
    env["PYTHONUTF8"] = "1"
    env.setdefault("PYTHONIOENCODING", "utf-8")
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    backend_log = BACKEND_LOG.open("a", encoding="utf-8")
    backend_log.write(f"\n[{stamp()}] launching backend with {sys.executable}\n")
    backend_log.flush()
    return subprocess.Popen(
        [sys.executable, str(SERVER)],
        cwd=str(ROOT),
        env=env,
        stdout=backend_log,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        creationflags=flags,
    )


def wait_for_health(port: int, timeout_seconds: float) -> dict | None:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        health = get_json(url(port), timeout=1.5)
        if health and health.get("ok"):
            return health
        time.sleep(0.5)
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Launch AIQuantAgent local backend.")
    parser.add_argument("--port", type=int, default=int(os.environ.get("AI_QUANT_AGENT_PORT", DEFAULT_PORT)))
    parser.add_argument("--no-open", action="store_true", help="Do not open the browser after health check.")
    parser.add_argument("--wait", type=float, default=18.0, help="Seconds to wait for /api/health.")
    args = parser.parse_args()

    os.chdir(ROOT)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    LAUNCHER_LOG.write_text(f"[{stamp()}] launcher started\n", encoding="utf-8")

    log(f"Project: {ROOT}")
    log(f"Python: {sys.executable}")
    for item in dependency_status():
        log(f"Dependency {item}")

    health = get_json(url(args.port), timeout=1.5)
    if health and health.get("ok"):
        log(f"Backend already running: version {health.get('version', '--')}")
    elif port_open(args.port):
        log(f"Port {args.port} is occupied but /api/ping did not return AIQuantAgent.")
        log(f"Please run stop.cmd, then start again. Backend log: {BACKEND_LOG}")
        return 2
    else:
        log("Backend is not running; starting it now.")
        process = start_backend(args.port)
        log(f"Backend process started: pid {process.pid}")
        health = wait_for_health(args.port, args.wait)
        if not health:
            log(f"Backend did not answer /api/ping within {args.wait:.0f}s.")
            log(f"Backend log: {BACKEND_LOG}")
            return 1
        log(f"Backend healthy: version {health.get('version', '--')}")

    target = f"http://127.0.0.1:{args.port}"
    if not args.no_open:
        webbrowser.open(target)
        log(f"Opened browser: {target}")
    else:
        log(f"Browser open skipped. URL: {target}")
    log(f"Launcher log: {LAUNCHER_LOG}")
    log(f"Backend log: {BACKEND_LOG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
