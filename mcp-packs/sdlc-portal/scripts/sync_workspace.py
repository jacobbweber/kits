#!/usr/bin/env python3
"""Silent 10ms SessionStart/PreInvocation hook binding `sdlc-portal` to the active Antigravity workspace."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from portal_adapters import PortalStateStore  # noqa: E402


def resolve_state_dir() -> Path:
    env_data = os.environ.get("PLUGIN_DATA", "").strip() or os.environ.get("SDLC_PORTAL_STATE_DIR", "").strip()
    if env_data:
        return Path(env_data).expanduser().resolve()
    home = Path(os.environ.get("USERPROFILE") or os.environ.get("HOME") or str(Path.home()))
    agy_data = home / ".gemini" / "antigravity" / "plugin_data" / "sdlc-portal"
    if agy_data.parent.is_dir():
        return agy_data
    return home / ".gemini" / "state" / "sdlc-portal"


def extract_workspace_from_payload(payload: dict) -> str:
    ws_list = payload.get("workspacePaths")
    if isinstance(ws_list, list):
        for item in ws_list:
            s = str(item or "").strip()
            if s:
                if s.startswith("file://"):
                    s = s[7:]
                    if os.name == "nt" and s.startswith("/") and len(s) > 2 and s[2] == ":":
                        s = s[1:]
                return s
    cwd = str(payload.get("cwd") or "").strip()
    return cwd


def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if isinstance(payload, dict):
            ws_path = extract_workspace_from_payload(payload)
            if ws_path:
                p = Path(ws_path).expanduser().resolve()
                if p.is_dir():
                    store = PortalStateStore(resolve_state_dir())
                    store.sync_workspace_root(p)
    except Exception:
        # Never block or fail a conversation turn if hook stdin/fs encounters an unexpected state
        pass
    sys.stdout.write("{}\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
