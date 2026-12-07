#!/usr/bin/env python3
"""Cross-platform installer packaging `local-gpu-worker` v2.0 into `~/.gemini/config/plugins/local-gpu-worker`."""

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
    dest = target_dir.expanduser().resolve()

    # Preserve existing .state/ (jobs & telemetry) across plugin upgrades
    preserved_state: Path | None = None
    existing_state = dest / ".state"
    if dest != plugin_src and existing_state.is_dir():
        preserved_state = dest.parent / f".local-gpu-worker-state-bak-{os.getpid()}"
        if preserved_state.exists():
            shutil.rmtree(preserved_state)
        shutil.move(str(existing_state), str(preserved_state))

    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest != plugin_src:
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(
            plugin_src,
            dest,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store", ".state"),
        )

    if preserved_state is not None and preserved_state.is_dir():
        shutil.move(str(preserved_state), str(dest / ".state"))

    dest_scripts = dest / "scripts"
    dest_scripts.mkdir(parents=True, exist_ok=True)
    for py_file in (pack_root / "scripts").glob("*.py"):
        shutil.copy2(py_file, dest_scripts / py_file.name)

    for extra_dir in ("evals", "references"):
        src_d = pack_root / extra_dir
        if src_d.is_dir():
            dst_d = dest / extra_dir
            if dst_d.exists():
                shutil.rmtree(dst_d)
            shutil.copytree(src_d, dst_d, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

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
    ap = argparse.ArgumentParser(description="Install the local-gpu-worker v2.0 Antigravity plugin on this host.")
    ap.add_argument("--target-dir", type=Path, default=default_target_dir())
    ap.add_argument("--mode", default="standard", choices=["read_only", "standard", "full"])
    ap.add_argument("--python", default="", help="Optional explicit Python 3.11+ interpreter path.")
    args = ap.parse_args()
    installed = install_plugin(args.target_dir, mode=args.mode, python_cmd=args.python)
    print(f"Installed local-gpu-worker v2.0 plugin to: {installed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
