# CodeSpace 2050 (`codespace` · `v1.0.0`)

Portable, **zero-admin**, zero-native-binary **3D Spatial Architecture Cockpit + 13-Tool Stdio MCP Server**. Runs on any machine with **Node.js 18+** (`NO npm install`, `NO admin rights`, `NO node_modules/`, `0` `.exe`/`.dll`/`.node` binaries, `0` outbound CDN requests).

- **6 Supported Languages:** TypeScript/JavaScript, C# (`.csproj`), C++/Unreal (`.Build.cs`), PowerShell (`.ps1`/`.psm1`), Python (`.py`), and Rust (`.rs`).
- **Branch Diff & Branch-Only Focus:** Detects branch diffs vs default base (`main` / `master` / `develop` / `origin/HEAD`) including monorepo subfolders and worktrees, with **Changed Only**, **+ Callers**, and **Dim Rest** canvas modes.
- **5-Lab Interactive Architecture Field Course:** Real-engine **Broken ↔ Fixed** 3D labs teaching L1 cluster cycles, God Modules, boundary leaks, healthy vs. fragile fan-in, and L3 symbol cohesion.
- **13-Tool Deterministic MCP Server:** 6 read-only topology/diagnostics tools + 1 post-edit `codespace_check_diff_health` gate + 3 pre-flight live Ghost Diff tools + 3 isolated AI Semantic Overlay tools.
- **Isolated Storage:** AI Semantic Overlay notes (`~/.codespace/overlays/`) and MCP Ghost Diff proposals (`~/.codespace/ghost-diffs/`) persist outside target repos so `git status` stays clean.

---

## Internal Layout

```text
codespace/
├── README.md                  # Pack overview, copy/install instructions & helper prompts
├── SKILL.md                   # Portable agent skill (`codespace`)
├── PORTABLE_README.txt        # Quick desk card for standalone portable use
├── package.json               # Minimal ESM manifest (zero runtime dependencies)
├── setup-codespace.ps1        # Safe, idempotent deploy + PS 5.1 / PS 7 profile setup helper
├── start-codespace.ps1        # PowerShell zero-admin launcher (Yellow scan -> Green ready -> optional -Open)
├── start-codespace.cmd        # CMD / double-click launcher
├── dist/                      # Pre-built offline static UI (zero CDN links)
├── scripts/                   # Pure-Node Companion Bridge, 13-tool MCP server & 6-language scanners
├── src/core/                  # Shared pure-ESM Core / Policy engine (single source of truth)
└── vendor/
    ├── typescript.cjs         # Vendored pure-JS TypeScript CJS parser (Apache-2.0)
    └── NOTICE.txt             # Upstream TypeScript attribution
```

---

## Copy / Install Commands

> **Stockpile Rule:** Always **copy** `mcp-packs/codespace/` into a local tools/services directory — never run live daemons or point global MCP configs directly at a `kits/` Git checkout.

### 1. Copy & Optional One-Time PowerShell Setup

```powershell
# Windows (PowerShell) — prompts to deploy to $HOME\workshop\services\prod\codespace (or custom path)
# and safely adds/updates a marker-scoped Start-CodeSpace function ONLY for installed shells (PS 5.1 / PS 7).
.\mcp-packs\codespace\setup-codespace.ps1
```

Or copy manually:

```powershell
# Windows (PowerShell)
Copy-Item -Recurse -Force .\mcp-packs\codespace "$HOME\workshop\services\prod\codespace"
```

```bash
# macOS / Linux
cp -R ./mcp-packs/codespace ~/workshop/services/prod/codespace
```

*(Pass `-UninstallProfile` to `setup-codespace.ps1` later to cleanly remove the `Start-CodeSpace` block without touching any other profile lines.)*

### 2. Run the Spatial Cockpit (UI + Live Link on One Port)

```powershell
# If you installed the profile helper (new shell):
Start-CodeSpace -Path "C:\path\to\your-repo" -Open

# Or run the launcher directly:
cd "$HOME\workshop\services\prod\codespace"
.\start-codespace.ps1 -Path "C:\path\to\your-repo" -Open
```

Prints **Yellow** while scanning, waits for `/health` `ready: true`, prints **Green** when ready, and only then opens `http://127.0.0.1:5179/`.  
Options: `-Port 5180` · `-NoTests` (faster rescans on huge repos) · `-HostTools` (opt-in CLI diagnostics) · `-Open` (auto-open browser after scan finishes).  
For laptops / integrated GPUs / RDP, open **Display** in the top bar and toggle **Eco / Perf Mode**.

### 3. Wire the 13-Tool MCP Server into Any AI Client

Add to your client's MCP config (Antigravity, Claude Code, Cursor, Codex, VS Code + Copilot):

```json
{
  "mcpServers": {
    "codespace": {
      "command": "node",
      "args": [
        "<path-to-copied-codespace>/scripts/mcp-server.mjs",
        "--dir",
        "<path-to-your-repo>"
      ]
    }
  }
}
```

Optional flags: `--host-tools` (enable opt-in installed CLI diagnostics: `dotnet`, `tsc`, `pwsh`, `pssa`, `python`, `ruff`), `--allow-any-dir` (unlock repo root).

*(To install the companion agent skill, copy `SKILL.md` into `.agents/skills/codespace/SKILL.md`.)*

---

## 13 MCP Tools Summary

| Group | Tools | Purpose |
| :--- | :--- | :--- |
| **Read Structural Truth (6)** | `codespace_get_overview`, `codespace_list_modules`, `codespace_get_module`, `codespace_get_blast_radius`, `codespace_get_coupling_and_boundaries`, `codespace_get_diagnostics` | Inspect clusters, modules, callers, coupling, boundary leaks, and `ERR → GRAPH → LINT` queues. |
| **Post-Edit Gate (1)** | `codespace_check_diff_health` | Returns `PASS` / `WARN` / `BLOCK` over the live git diff (or full repo when clean). |
| **Pre-Flight Ghost Diff (3)** | `codespace_propose_ghost_diff`, `codespace_get_ghost_diffs`, `codespace_clear_ghost_diff` | Simulates proposed nodes/edges in memory with Before → After verdicts + live 3D Approve/Reject. |
| **AI Semantic Overlay (3)** | `codespace_get_overlay`, `codespace_upsert_overlay_note`, `codespace_clear_overlay` | Stores optional domain intent & invariants outside the repo with SHA-256 `STALE` detection. |

---

## Security & Offline Boundaries

- Binds strictly to `127.0.0.1` (never `0.0.0.0`); rejects non-localhost `Origin` headers (`403`).
- Blocks path/symlink traversal, `.env*`, `.git`, `node_modules`, build/cache dirs, and caps reads/writes at `1 MB`.
- Zero external CDN requests, zero telemetry, zero native binaries.

---

## Optional Helper Prompts

Copy-paste any of these prompts to steer your AI client through CodeSpace's 13-tool MCP server with minimal token waste.

### 1. Entering an Unfamiliar Repo (Orientation & Risk Map)

> *"Before opening raw files, use `codespace_get_overview` and `codespace_get_coupling_and_boundaries` to map this repo. Give me the top 3 architectural hubs, any circular dependencies or boundary leaks, and the 2 best files to read first."*

- **Why it works:** Grounds the agent in exact cluster topology and real dependency bottlenecks before it burns context reading random files.

### 2. Before Editing a Shared or Scary File (Blast-Radius Check)

> *"Before changing `<file>`, run `codespace_get_blast_radius` and `codespace_get_module`. List its direct and transitive callers, any shared contracts it owns, and whether it sits in an untested hub."*

- **Why it works:** Surfaces downstream breakage and contract boundaries before a single line is touched.

### 3. Pre-Flighting a Refactor in 3D (Live Ghost Diff)

> *"Don't edit files yet. Propose the refactor for `<module>` using `codespace_propose_ghost_diff` (explicit `addModules`, `addEdges`, and `removeEdges`). Report the before/after boundary compliance and cycle deltas, then stop so I can review it in the 3D cockpit and check `codespace_get_ghost_diffs` for my Approve/Reject."*

- **Why it works:** Lets you inspect structural impact spatially and approve or reject the blueprint before the agent rewrites code.

### 4. After AI Finishes Coding (Pre-Commit Architecture Gate)

> *"Run `codespace_check_diff_health` on the working tree before committing. If it returns `BLOCK`, stop and fix any new cycles, boundary leaks, or god-module regressions first."*

- **Why it works:** Turns CodeSpace into a deterministic pre-commit gate so architectural drift fails fast instead of piling up silently.

### 5. Turning a Messy Repo Into a Personal Architecture Lesson

> *"Use `codespace_get_diagnostics` and `codespace_get_coupling_and_boundaries` to find the single highest-signal architectural flaw here. Don't fix it yet—explain what concretely breaks because of it, and pin that explanation as a `teaching` overlay note with `codespace_upsert_overlay_note`."*

- **Why it works:** Attaches durable, repo-grounded architectural lessons directly to the live 3D node without polluting `git status`.

### 6. Leaving Durable Domain Context for Future Sessions

> *"Save the non-obvious business invariant (or intentional boundary exception) for `<file>` as an `intent` overlay note via `codespace_upsert_overlay_note` so future sessions see why it exists when inspecting the graph."*

- **Why it works:** Persists design rationale outside the repo with automatic SHA-256 `STALE` detection whenever the file later changes.

### Set It and Forget It (`AGENTS.md` / `SKILL.md`)

Drop these 3 lines into a target repo's `AGENTS.md` (or your agent's `SKILL.md`) so the workflow triggers automatically without re-pasting prompts:

```markdown
- Before editing shared/core modules, call `codespace_get_blast_radius` to check callers and contracts.
- Before multi-file structural refactors, submit a proposal with `codespace_propose_ghost_diff` and wait for human approval.
- Before committing, run `codespace_check_diff_health` and resolve any `BLOCK` findings.
```
