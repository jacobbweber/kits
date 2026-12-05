#!/usr/bin/env python3
"""Cross-platform installer copying companion-memory/plugin into Antigravity's global plugins dir."""

from __future__ import annotations

import argparse
import os
import shutil
import stat
from pathlib import Path


def default_target_dir() -> Path:
    home = os.environ.get("USERPROFILE") or os.environ.get("HOME") or str(Path.home())
    return Path(home) / ".gemini" / "config" / "plugins" / "companion-memory"


def install_plugin(target_dir: Path) -> Path:
    plugin_src = Path(__file__).resolve().parent.parent
    target_dir = target_dir.expanduser().resolve()
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    if target_dir.exists():
        shutil.rmtree(target_dir)
    shutil.copytree(
        plugin_src,
        target_dir,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
    )
    if os.name != "nt":
        for script in (target_dir / "scripts").glob("*"):
            if script.is_file():
                mode = script.stat().st_mode
                script.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return target_dir


def main() -> int:
    parser = argparse.ArgumentParser(description="Install the companion-memory Antigravity plugin locally.")
    parser.add_argument(
        "--target-dir",
        type=Path,
        default=default_target_dir(),
        help="Destination plugin directory (default: ~/.gemini/config/plugins/companion-memory)",
    )
    args = parser.parse_args()
    dest = install_plugin(args.target_dir)
    print(f"Installed companion-memory plugin to: {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
