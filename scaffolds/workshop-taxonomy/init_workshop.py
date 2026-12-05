#!/usr/bin/env python3
"""Idempotently initialize the 6-folder `workshop/` taxonomy on Windows, Linux, or macOS."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

TAXONOMY_DIRS: tuple[str, ...] = (
    "development",
    "sandbox",
    "scratch",
    "services/prod",
    "services/qa",
    "archive",
    "trash",
)


def init_workshop(target: Path, overwrite_readme: bool = False, no_readme: bool = False, dry_run: bool = False) -> dict:
    kit_root = Path(__file__).resolve().parent
    readme_src = kit_root / "workshop" / "README.md"
    created_dirs: list[str] = []
    existing_dirs: list[str] = []

    if not target.exists():
        created_dirs.append(str(target))
        if not dry_run:
            target.mkdir(parents=True, exist_ok=True)

    for rel in TAXONOMY_DIRS:
        p = target / rel
        if p.exists():
            existing_dirs.append(rel)
        else:
            created_dirs.append(rel)
            if not dry_run:
                p.mkdir(parents=True, exist_ok=True)

    readme_dst = target / "README.md"
    readme_action = "skipped"
    if not no_readme and readme_src.is_file():
        if not readme_dst.exists() or overwrite_readme:
            readme_action = "written" if not dry_run else "would_write"
            if not dry_run:
                shutil.copyfile(readme_src, readme_dst)
        else:
            readme_action = "kept_existing"

    return {
        "target": str(target),
        "dry_run": dry_run,
        "created_dirs": created_dirs,
        "existing_dirs": existing_dirs,
        "readme": readme_action,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Bootstrap the standard 6-folder `workshop/` workspace taxonomy.")
    default_target = Path.home() / "workshop"
    parser.add_argument(
        "--target",
        type=Path,
        default=default_target,
        help=f"Target workshop root path (default: {default_target}; on Windows e.g. D:\\workshop).",
    )
    parser.add_argument("--overwrite-readme", action="store_true", help="Overwrite an existing <target>/README.md.")
    parser.add_argument("--no-readme", action="store_true", help="Create directories only without copying README.md.")
    parser.add_argument("--dry-run", action="store_true", help="Preview folders to be created without writing to disk.")
    args = parser.parse_args()

    res = init_workshop(
        target=args.target.expanduser().resolve(),
        overwrite_readme=args.overwrite_readme,
        no_readme=args.no_readme,
        dry_run=args.dry_run,
    )
    mode = "[DRY-RUN] " if res["dry_run"] else ""
    print(f"{mode}Workshop target: {res['target']}")
    print(f"  Created folders ({len(res['created_dirs'])}): {', '.join(res['created_dirs']) or 'none (all present)'}")
    print(f"  Already present ({len(res['existing_dirs'])}): {', '.join(res['existing_dirs']) or 'none'}")
    print(f"  Root README.md : {res['readme']}")


if __name__ == "__main__":
    main()
