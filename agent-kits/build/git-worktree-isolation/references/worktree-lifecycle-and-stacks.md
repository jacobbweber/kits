# Git Worktree Lifecycle, Lockfile Bootstrap & Pitfalls

## 1. Polyglot Lockfile Bootstrap Matrix

Git worktrees share `.git` objects and refs with the main repository, **not** untracked build/dependency directories (`node_modules/`, `.venv/`, `target/`, `bin/`, `obj/`). Detect the lockfile and run the deterministic install command inside the new worktree:

| Marker File(s) in Worktree | Recommended Bootstrap Command | Fast Baseline Verification |
| :--- | :--- | :--- |
| `pnpm-lock.yaml` | `pnpm install --frozen-lockfile` | `pnpm test` (or `pnpm run build`) |
| `yarn.lock` | `yarn install --immutable` (or `--frozen-lockfile`) | `yarn test` |
| `bun.lockb` / `bun.lock` | `bun install --frozen-lockfile` | `bun test` |
| `package-lock.json` | `npm ci` | `npm test` |
| `uv.lock` | `uv sync --frozen` | `uv run pytest` |
| `poetry.lock` | `poetry install` | `poetry run pytest` |
| `pyproject.toml` / `requirements.txt` | Create local `.venv` + `pip install -e .[dev]` or `-r requirements.txt` | `pytest` |
| `Cargo.toml` | `cargo check` | `cargo test` |
| `go.mod` | `go mod download` | `go test ./...` |
| `*.sln` / `*.csproj` | `dotnet restore` | `dotnet test --no-restore` |

---

## 2. High-Frequency Worktree Pitfalls & Fixes

| Pitfall | Symptom | Prevention / Fix |
| :--- | :--- | :--- |
| **Unignored `.worktrees/`** | `git status` in the main workspace suddenly shows 1,000+ untracked duplicate files. | Always verify `git check-ignore -q .worktrees` before `git worktree add`, or use sibling `../<repo>-worktrees/`. |
| **Branch Already Checked Out** | `fatal: '<branch>' is already checked out at '<path>'` | Git prevents two worktrees on the same branch. Create a new topic branch (`-b <branch>`) or detach (`--detach`) for read-only inspection. |
| **Windows Directory Lock on Removal** | `Permission denied` / `failed to delete` during `git worktree remove` on Windows. | Ensure no terminal, language server, dev server, or test watcher has its CWD inside the worktree before removing it. |
| **Missing Untracked `.env` Files** | Baseline integration tests fail immediately in the new worktree with missing env vars. | Check whether `.env` / `.env.test` exists in the primary workspace; copy only non-production dev config if needed. |
| **Submodules Uninitialized** | Build fails on missing vendor paths inside worktree. | Run `git submodule update --init --recursive` inside the new worktree. |
| **Manually Deleted Worktree Folder** | Stale metadata lingers in `.git/worktrees/`. | Run `git worktree prune -v` from the main repository. |
