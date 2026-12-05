# Git Worktree Isolation (`git-worktree-isolation`)

A cross-platform **Git worktree lifecycle kit (`Create` → `Verify Baseline` → `Teardown`)** for running isolated feature branches, risky refactors, or hotfixes in parallel without polluting your primary working tree.

---

## Why This Skill Exists

Creating ad-hoc `git worktree` folders by hand regularly hits avoidable snags:
- **Accidental Repo Pollution:** Creating `.worktrees/` inside a repo without verifying `git check-ignore` stages thousands of duplicate files.
- **Unverified Dirty Baselines:** Starting edits before running lockfile install + baseline tests hides pre-existing test failures.
- **Orphaned Worktrees & Unsafe Cleanup:** Leaving stale worktree metadata behind or deleting a worktree that still holds uncommitted work.

`git-worktree-isolation` enforces **ignore verification**, **polyglot lockfile bootstrap**, **clean baseline checks**, and **dirty-tree-guarded teardown** through a zero-dependency Python CLI (`worktree_manager.py`).

---

## Package Contents

```text
git-worktree-isolation/
├── README.md                                       # Overview, CLI usage, installation & helper prompts
├── SKILL.md                                        # Self-contained Create / Inspect / Teardown protocol (<= 150 lines)
├── references/
│   └── worktree-lifecycle-and-stacks.md            # Polyglot lockfile bootstrap matrix & Windows/POSIX worktree pitfalls
└── scripts/
    └── worktree_manager.py                         # Cross-platform CLI for status, guarded create, and safe teardown
```

---

## Quick CLI Usage

```bash
# List all active worktrees and whether each working tree is clean or dirty
python scripts/worktree_manager.py status

# Create an isolated worktree on a new branch (verifying .gitignore protection)
python scripts/worktree_manager.py create --branch feat/cache-ttl --base main --ensure-gitignore

# Safely remove a finished worktree and delete its merged branch
python scripts/worktree_manager.py remove --path .worktrees/feat-cache-ttl --delete-branch
```

---

## Installation

Copy `git-worktree-isolation/` into your target environment (zero `.prompt.md` shims required):

- **`.agents`-compatible tools (Antigravity, etc.):** `.agents/skills/git-worktree-isolation/` or `~/.agents/skills/git-worktree-isolation/`
- **VS Code / GitHub Copilot:** `.github/skills/git-worktree-isolation/`
- **Cursor / Claude Code / Codex:** `.cursor/skills/git-worktree-isolation/`, `.claude/skills/git-worktree-isolation/`, or `.codex/skills/git-worktree-isolation/`

---

## Optional Helper Prompts (Copy-Paste Reference Starters)

Invoke via `/git-worktree-isolation` or paste directly into chat:

- **Spin Up a Clean Isolated Worktree:**
  `"Use git-worktree-isolation to create an isolated worktree for branch [feat/name], install lockfile dependencies, and verify a green test baseline."`
- **Clean Up Finished Worktrees Safely:**
  `"Use git-worktree-isolation to inspect active worktrees and safely remove any clean, merged worktrees."`
