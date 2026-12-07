#!/usr/bin/env python3
"""Cross-platform installer packaging `local-gpu-worker` into `~/.gemini/config/plugins/local-gpu-worker`."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import sys
from pathlib import Path


def _home_dir() -> Path:
    for key in ("USERPROFILE", "HOME"):
        val = os.environ.get(key, "").strip()
        if val:
            return Path(val)
    return Path.home()


def default_target_dir() -> Path:
    return _home_dir() / ".gemini" / "config" / "plugins" / "local-gpu-worker"


def install_plugin(target_dir: Path, *, mode: str = "standard", python_cmd: str = "") -> Path:
    plugin_src = Path(__file__).resolve().parent.parent
    pack_root = plugin_src.parent
    engine_scripts_src = pack_root / "scripts"
    dest = target_dir.expanduser().resolve()

    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest != plugin_src:
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(
            plugin_src,
            dest,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
        )

    dest_scripts = dest / "scripts"
    dest_scripts.mkdir(parents=True, exist_ok=True)
    for py_file in engine_scripts_src.glob("*.py"):
        shutil.copy2(py_file, dest_scripts / py_file.name)

    resolved_python = python_cmd.strip() or sys.executable
    server_script = str((dest_scripts / "gpu_worker_mcp_server.py").resolve())

    mcp_cfg = {
        "mcpServers": {
            "gpu-worker": {
                "command": resolved_python,
                "args": [server_script, "--mode", mode],
            }
        }
    }
    (dest / "mcp_config.json").write_text(json.dumps(mcp_cfg, indent=2) + "\n", encoding="utf-8", newline="\n")

    if os.name != "nt":
        for script in dest_scripts.glob("*.py"):
            st = script.stat().st_mode
            script.chmod(st | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    return dest


def main() -> int:
    ap = argparse.ArgumentParser(description="Install the local-gpu-worker Antigravity plugin on this host.")
    ap.add_argument("--target-dir", type=Path, default=default_target_dir())
    ap.add_argument("--mode", default="standard", choices=["read_only", "standard", "full"])
    ap.add_argument("--python", default="", help="Optional explicit Python 3.11+ interpreter path.")
    args = ap.parse_args()
    installed = install_plugin(args.target_dir, mode=args.mode, python_cmd=args.python)
    print(f"Installed local-gpu-worker plugin to: {installed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
