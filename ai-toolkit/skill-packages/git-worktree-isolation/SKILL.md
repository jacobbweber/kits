---
name: git-worktree-isolation
description: >-
  Create, bootstrap, baseline-verify, inspect, and safely tear down isolated Git
  worktrees for parallel branch development, risky spikes, or hotfixes without
  disturbing the primary working tree. Use when spinning up an isolated branch
  workspace, running parallel tasks on one repository, or cleaning up finished
  worktrees without losing uncommitted changes.
user-invocable: true
---

# Git Worktree Isolation (`git-worktree-isolation`)

## Core Purpose
Manage the **full lifecycle (`Create` → `Verify Baseline` → `Teardown`)** of isolated Git worktrees across Windows, macOS, and Linux—preventing untracked worktree commits, broken lockfile installs, pre-existing test noise, and accidental data loss on removal.

---

## Hard Safety Locks
- **Mandatory `.gitignore` Gate for Project-Local Worktrees:** Never create a worktree inside the repository root (`.worktrees/` or `worktrees/`) until `git check-ignore` confirms that folder is ignored by Git.
- **Never Start Feature Edits on a Red Baseline Silently:** Run the project's fast baseline build/test check inside the new worktree first. If baseline tests already fail, report the exact pre-existing failures and pause for user confirmation before making changes.
- **Dirty-Tree Protection on Teardown:** Never force-remove (`--force`) a worktree or delete a branch (`-D`) with uncommitted modifications, untracked files, or unmerged commits without explicit user approval.

---

## Three Operating Modes

| Mode | Trigger Cue | Action |
| :--- | :--- | :--- |
| **`Create`** *(Default)* | *"Spin up a worktree for..."*, parallel feature/spike/hotfix | Resolve safe directory → verify ignore rules → `git worktree add` → bootstrap deps → verify baseline. |
| **`Inspect`** | *"List active worktrees"* | Run `python scripts/worktree_manager.py status` to inspect paths, branches, and dirty state. |
| **`Teardown`** | *"Clean up / remove worktree..."* | Verify clean git status + merge/push state → `git worktree remove` → `git worktree prune` → optional safe branch delete (`-d`). |

---

## Execution Protocol

Read [`references/worktree-lifecycle-and-stacks.md`](./references/worktree-lifecycle-and-stacks.md) for polyglot lockfile detection, `.env` / local config handling, and edge-case recovery. Run `python scripts/worktree_manager.py --help` for deterministic operations.

### 1. Resolve Target Worktree Root (`Create` Mode)
Follow this deterministic directory priority:
1. **Existing project-local folder:** `.worktrees/` (preferred) or `worktrees/` if already present.
2. **Existing sibling folder:** `../<repo-name>-worktrees/` if already present.
3. **Workspace instructions:** Check `AGENTS.md` (or repo contributing docs) if a worktree location convention is documented.
4. **Ask once if ambiguous:** Offer **(A)** `.worktrees/<slug>` *(project-local, `.gitignore`-verified)* or **(B)** `../<repo-name>-worktrees/<slug>` *(sibling directory outside repo tree)*.

### 2. Create & Verify Ignore Safety
Use `scripts/worktree_manager.py create` (or equivalent safe sequence):

```bash
# Create an isolated worktree on a new branch from main/HEAD
python scripts/worktree_manager.py create --branch feat/retry-budget --base HEAD --ensure-gitignore
```

- If creating an existing remote branch instead of a new branch, pass `--existing-branch <name>`.
- Note: Git forbids checking out the **same branch** in two worktrees simultaneously.

### 3. Bootstrap Dependencies & Local Config
Inside the new worktree path:
1. **Install dependencies** matching the exact lockfile (`npm ci`, `pnpm install --frozen-lockfile`, `uv sync`, `dotnet restore`, `cargo check`, `go mod download`) per [`references/worktree-lifecycle-and-stacks.md`](./references/worktree-lifecycle-and-stacks.md).
2. **Check untracked local runtime config:** Note if ignored local files (e.g., `.env.local`) are required for tests—copy or symlink only with user awareness, never committing secrets.
3. **Verify Clean Baseline:** Run the fast test/build suite and report:
   - `Worktree Path` & `Branch`
   - `Dependency Bootstrap` outcome
   - `Baseline Check` (`N passed, 0 failed` — ready for work)

### 4. Safe Teardown (`Teardown` Mode)
When work in the worktree is merged or abandoned:
1. Run `python scripts/worktree_manager.py status` to confirm `clean` working tree status.
2. Switch any shell working directory out of the target worktree first (Windows locks open working directories).
3. Run `python scripts/worktree_manager.py remove --path "<worktree-path>"` (adds `--delete-branch` only if safely merged via `git branch -d`).
