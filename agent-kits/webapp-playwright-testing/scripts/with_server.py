#!/usr/bin/env python3
"""
Cross-platform local dev-server port detector and multi-server lifecycle wrapper.

Features:
  1. --detect-ports: Probes common localhost dev ports and prints active HTTP servers as JSON.
  2. Multi-server runner: Starts 1..N servers (with optional --cwd per server), waits for TCP
     readiness, executes your test command, and reliably kills the ENTIRE process tree on both
     Windows (taskkill /F /T) and POSIX (process groups) so node/vite/python children never leak.

Examples:
    python scripts/with_server.py --detect-ports

    python scripts/with_server.py \
      --server "npm run dev" --port 5173 \
      -- python recon_and_audit.py

    python scripts/with_server.py \
      --server "python -m http.server 8000" --port 8000 --cwd backend \
      --server "npm run dev -- --port 5173" --port 5173 --cwd frontend \
      -- python e2e_check.py
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

COMMON_DEV_PORTS = (3000, 3001, 4000, 4173, 4200, 5000, 5173, 5174, 8000, 8080, 8787, 8888)
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


def is_port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.4) -> bool:
    for candidate in (host, "localhost"):
        try:
            with socket.create_connection((candidate, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


def probe_http_port(port: int) -> dict[str, object] | None:
    if not is_port_open(port):
        return None
    url = f"http://127.0.0.1:{port}"
    info: dict[str, object] = {"port": port, "url": url, "status": None, "title": None}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "with-server-probe/1.0"})
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            info["status"] = resp.status
            snippet = resp.read(8192).decode("utf-8", errors="ignore")
            match = TITLE_RE.search(snippet)
            if match:
                info["title"] = " ".join(match.group(1).split())[:120]
    except Exception:
        info["status"] = "open-non-http-or-error"
    return info


def detect_ports(ports: tuple[int, ...] = COMMON_DEV_PORTS) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    for port in ports:
        res = probe_http_port(port)
        if res is not None:
            found.append(res)
    return found


def wait_until_ready(port: int, proc: subprocess.Popen[bytes], timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if is_port_open(port):
            return True
        if proc.poll() is not None:
            return False
        time.sleep(0.35)
    return False


def spawn_server(cmd: str, cwd: str | None) -> subprocess.Popen[bytes]:
    work_dir = str(Path(cwd).resolve()) if cwd else None
    if os.name == "nt":
        return subprocess.Popen(
            cmd,
            cwd=work_dir,
            shell=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
    return subprocess.Popen(
        cmd,
        cwd=work_dir,
        shell=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )


def kill_process_tree(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            proc.wait(timeout=4)
        except Exception:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                proc.kill()


def main() -> int:
    parser = argparse.ArgumentParser(description="Detect local dev servers or run a command with managed servers.")
    parser.add_argument("--detect-ports", action="store_true", help="Scan common localhost dev ports and exit")
    parser.add_argument("--server", action="append", dest="servers", help="Server start command (repeatable)")
    parser.add_argument("--port", action="append", dest="ports", type=int, help="Port matching each --server")
    parser.add_argument("--cwd", action="append", dest="cwds", help="Optional working dir matching --server")
    parser.add_argument("--timeout", type=float, default=30.0, help="Readiness timeout per server in seconds (default: 30)")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="Test command after '--'")
    args = parser.parse_args()

    if args.detect_ports:
        active = detect_ports()
        print(json.dumps({"active_servers": active, "count": len(active)}, indent=2))
        return 0

    if not args.servers or not args.ports:
        parser.error("Provide --detect-ports OR at least one --server and --port pair followed by '-- <command>'.")

    if len(args.servers) != len(args.ports):
        parser.error("Count of --server and --port flags must match.")

    cwds = args.cwds or []
    if cwds and len(cwds) != len(args.servers):
        parser.error("When --cwd is used, provide one --cwd per --server (use '.' for repo root).")

    cmd = list(args.command)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        parser.error("Missing test command after '--'.")

    procs: list[subprocess.Popen[bytes]] = []
    try:
        for idx, (srv_cmd, port) in enumerate(zip(args.servers, args.ports)):
            srv_cwd = cwds[idx] if cwds else None
            if is_port_open(port):
                print(f"[with_server] Port {port} already accepting connections; reusing existing listener.")
                continue
            print(f"[with_server] Starting ({idx + 1}/{len(args.servers)}): {srv_cmd} (port {port})")
            proc = spawn_server(srv_cmd, srv_cwd)
            procs.append(proc)
            if not wait_until_ready(port, proc, args.timeout):
                err_tail = ""
                if proc.stderr and proc.poll() is not None:
                    err_tail = proc.stderr.read().decode("utf-8", errors="replace")[-600:]
                print(f"ERROR: Server failed to listen on port {port} within {args.timeout}s.\n{err_tail}", file=sys.stderr)
                return 1
            print(f"[with_server] Ready on http://127.0.0.1:{port}")

        env = os.environ.copy()
        env.setdefault("TARGET_URL", f"http://127.0.0.1:{args.ports[-1]}")
        print(f"[with_server] Running command: {' '.join(cmd)} (TARGET_URL={env['TARGET_URL']})")
        completed = subprocess.run(cmd, env=env)
        return completed.returncode
    finally:
        if procs:
            print(f"[with_server] Terminating {len(procs)} managed server process tree(s)...")
            for proc in reversed(procs):
                kill_process_tree(proc)


if __name__ == "__main__":
    raise SystemExit(main())
