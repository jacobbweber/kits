#!/usr/bin/env python3
"""
Cross-platform Git worktree manager with .gitignore safety checks, stack detection,
and dirty-tree teardown guards.

Subcommands:
    python scripts/worktree_manager.py status
    python scripts/worktree_manager.py create --branch feat/auth-cache [--base HEAD] [--dir-mode local|sibling] [--ensure-gitignore]
    python scripts/worktree_manager.py remove --path .worktrees/feat-auth-cache [--delete-branch]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


def run_git(args: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd else None,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=check,
    )


def get_repo_root() -> Path:
    res = run_git(["rev-parse", "--show-toplevel"], check=False)
    if res.returncode != 0:
        raise RuntimeError("Current directory is not inside a Git repository.")
    return Path(res.stdout.strip()).resolve()


def slugify_branch(branch: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", branch.strip("/")).strip("-")
    return slug.replace("/", "-")


def detect_stack(worktree_path: Path) -> list[dict[str, str]]:
    checks = [
        ("pnpm-lock.yaml", "Node (pnpm)", "pnpm install --frozen-lockfile", "pnpm test"),
        ("yarn.lock", "Node (yarn)", "yarn install --immutable", "yarn test"),
        ("bun.lockb", "Bun", "bun install --frozen-lockfile", "bun test"),
        ("bun.lock", "Bun", "bun install --frozen-lockfile", "bun test"),
        ("package-lock.json", "Node (npm)", "npm ci", "npm test"),
        ("uv.lock", "Python (uv)", "uv sync --frozen", "uv run pytest"),
        ("poetry.lock", "Python (poetry)", "poetry install", "poetry run pytest"),
        ("pyproject.toml", "Python (pyproject)", "python -m pip install -e .", "pytest"),
        ("requirements.txt", "Python (pip)", "python -m pip install -r requirements.txt", "pytest"),
        ("Cargo.toml", "Rust (Cargo)", "cargo check", "cargo test"),
        ("go.mod", "Go", "go mod download", "go test ./..."),
    ]
    found: list[dict[str, str]] = []
    seen_families: set[str] = set()
    for marker, stack, bootstrap, verify in checks:
        family = stack.split()[0]
        if family in seen_families:
            continue
        if (worktree_path / marker).exists():
            found.append({"stack": stack, "bootstrap": bootstrap, "verify": verify})
            seen_families.add(family)
    if list(worktree_path.glob("*.sln")) or list(worktree_path.glob("*.csproj")):
        found.append({"stack": ".NET", "bootstrap": "dotnet restore", "verify": "dotnet test --no-restore"})
    return found


def parse_worktrees(repo_root: Path) -> list[dict[str, object]]:
    res = run_git(["worktree", "list", "--porcelain"], cwd=repo_root)
    entries: list[dict[str, object]] = []
    current: dict[str, object] = {}
    for line in res.stdout.splitlines() + [""]:
        if not line.strip():
            if current:
                wt_path = Path(str(current["path"]))
                dirty = False
                if wt_path.exists():
                    st = run_git(["status", "--porcelain"], cwd=wt_path, check=False)
                    dirty = bool(st.stdout.strip())
                current["dirty"] = dirty
                entries.append(current)
                current = {}
            continue
        if line.startswith("worktree "):
            current["path"] = line[len("worktree ") :].strip()
        elif line.startswith("HEAD "):
            current["head"] = line[len("HEAD ") :].strip()[:12]
        elif line.startswith("branch "):
            current["branch"] = line[len("branch ") :].strip().removeprefix("refs/heads/")
        elif line == "detached":
            current["branch"] = "(detached)"
    return entries


def resolve_base_dir(repo_root: Path, dir_mode: str | None) -> tuple[Path, bool]:
    """Returns (base_dir, is_inside_repo)."""
    if dir_mode == "sibling":
        return (repo_root.parent / f"{repo_root.name}-worktrees").resolve(), False
    if dir_mode == "local":
        return (repo_root / ".worktrees").resolve(), True

    # Auto-detect existing convention
    if (repo_root / ".worktrees").is_dir():
        return (repo_root / ".worktrees").resolve(), True
    if (repo_root / "worktrees").is_dir():
        return (repo_root / "worktrees").resolve(), True
    sibling = (repo_root.parent / f"{repo_root.name}-worktrees").resolve()
    if sibling.is_dir():
        return sibling, False
    return (repo_root / ".worktrees").resolve(), True


def ensure_local_ignored(repo_root: Path, local_dir: Path, auto_update: bool) -> None:
    rel = local_dir.relative_to(repo_root).as_posix()
    probe = run_git(["check-ignore", "-q", f"{rel}/"], cwd=repo_root, check=False)
    if probe.returncode == 0:
        return
    if not auto_update:
        raise RuntimeError(
            f"Project-local worktree root '{rel}/' is NOT ignored by Git. "
            f"Add '/{rel}/' to .gitignore, pass --ensure-gitignore, or use --dir-mode sibling."
        )
    gitignore = repo_root / ".gitignore"
    existing = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
    newline = "" if (not existing or existing.endswith("\n")) else "\n"
    gitignore.write_text(f"{existing}{newline}/{rel}/\n", encoding="utf-8")
    verify = run_git(["check-ignore", "-q", f"{rel}/"], cwd=repo_root, check=False)
    if verify.returncode != 0:
        raise RuntimeError(f"Failed to verify gitignore rule for '{rel}/'.")


def cmd_status() -> int:
    repo_root = get_repo_root()
    items = parse_worktrees(repo_root)
    print(json.dumps({"repository": str(repo_root), "worktrees": items}, indent=2))
    return 0


def cmd_create(args: argparse.Namespace) -> int:
    repo_root = get_repo_root()
    base_dir, is_local = resolve_base_dir(repo_root, args.dir_mode)

    if is_local:
        ensure_local_ignored(repo_root, base_dir, args.ensure_gitignore)

    base_dir.mkdir(parents=True, exist_ok=True)
    branch_name = args.existing_branch or args.branch
    target_path = (base_dir / slugify_branch(branch_name)).resolve()
    if target_path.exists():
        raise RuntimeError(f"Target worktree path already exists: {target_path}")

    if args.existing_branch:
        git_cmd = ["worktree", "add", str(target_path), args.existing_branch]
    else:
        git_cmd = ["worktree", "add", "-b", args.branch, str(target_path), args.base]

    res = run_git(git_cmd, cwd=repo_root, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"git worktree add failed:\n{res.stderr.strip()}")

    stacks = detect_stack(target_path)
    print(
        json.dumps(
            {
                "status": "created",
                "worktree_path": str(target_path),
                "branch": branch_name,
                "inside_repo": is_local,
                "detected_stacks": stacks,
            },
            indent=2,
        )
    )
    return 0


def cmd_remove(args: argparse.Namespace) -> int:
    repo_root = get_repo_root()
    target = Path(args.path).resolve()

    if not target.exists():
        run_git(["worktree", "prune"], cwd=repo_root, check=False)
        raise RuntimeError(f"Worktree path does not exist (ran prune): {target}")

    if Path.cwd().resolve().is_relative_to(target):
        raise RuntimeError("Current working directory is inside the target worktree; cd to repo root before removing.")

    status_res = run_git(["status", "--porcelain"], cwd=target, check=False)
    if status_res.stdout.strip() and not args.force:
        raise RuntimeError(
            f"Refusing to remove dirty worktree '{target}'. Commit/stash changes first, or pass --force explicitly."
        )

    branch_res = run_git(["branch", "--show-current"], cwd=target, check=False)
    branch_name = branch_res.stdout.strip()

    rm_args = ["worktree", "remove", *(["--force"] if args.force else []), str(target)]
    rm_res = run_git(rm_args, cwd=repo_root, check=False)
    if rm_res.returncode != 0:
        raise RuntimeError(f"git worktree remove failed:\n{rm_res.stderr.strip()}")

    run_git(["worktree", "prune"], cwd=repo_root, check=False)

    branch_deleted = False
    if args.delete_branch and branch_name:
        del_res = run_git(["branch", "-d", branch_name], cwd=repo_root, check=False)
        if del_res.returncode == 0:
            branch_deleted = True
        else:
            print(f"WARN: Kept branch '{branch_name}' because it is not fully merged:\n{del_res.stderr.strip()}", file=sys.stderr)

    print(json.dumps({"status": "removed", "path": str(target), "branch": branch_name, "branch_deleted": branch_deleted}, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Safe cross-platform Git worktree lifecycle helper.")
    sub = parser.add_subparsers(dest="subcommand", required=True)

    sub.add_parser("status", help="List active worktrees and their clean/dirty status as JSON")

    p_create = sub.add_parser("create", help="Create an isolated worktree safely")
    b_group = p_create.add_mutually_exclusive_group(required=True)
    b_group.add_argument("--branch", help="New branch name to create")
    b_group.add_argument("--existing-branch", help="Existing local/remote branch to check out")
    p_create.add_argument("--base", default="HEAD", help="Base ref when creating a new branch (default: HEAD)")
    p_create.add_argument("--dir-mode", choices=["local", "sibling"], help="Force .worktrees/ (local) or ../<repo>-worktrees/ (sibling)")
    p_create.add_argument("--ensure-gitignore", action="store_true", help="Append /.worktrees/ to .gitignore if not yet ignored")

    p_remove = sub.add_parser("remove", help="Verify clean state and remove a worktree safely")
    p_remove.add_argument("--path", required=True, help="Path to the worktree directory to remove")
    p_remove.add_argument("--delete-branch", action="store_true", help="Delete the branch safely via 'git branch -d' if merged")
    p_remove.add_argument("--force", action="store_true", help="Force removal even with uncommitted files (use only when confirmed)")

    args = parser.parse_args()
    try:
        if args.subcommand == "status":
            return cmd_status()
        if args.subcommand == "create":
            return cmd_create(args)
        if args.subcommand == "remove":
            return cmd_remove(args)
        return 1
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
