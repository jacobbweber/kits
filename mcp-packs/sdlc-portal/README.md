# Guided SDLC Doc Portal (`sdlc-portal`)

Grounded Minimalist **MCP App + Agent Skill** (`v1.2.0`) built on open standards (`@modelcontextprotocol/ext-apps` + `agentskills.io` `SKILL.md`) that turns plain Git-tracked Markdown specifications (`AGENTS.md`, `docs/product.md`, `docs/architecture.md`, `docs/features/00-backlog.md`, `feature-overview.md`, `engineering-design.md`) into an interactive, section-by-section **SDLC Project Builder** across **both Antigravity and Visual Studio Code**—with zero repo clutter, zero Node/npm build requirement, and zero external CDN dependencies.

---

## Architecture: 1 Shared Core + 2 Thin IDE Host Subfolders

Following **Adapter separation**, 95% of the package (`SKILL.md`, `templates/`, `scripts/`, `ui/`) lives once at the pack root, while thin IDE-specific manifests and installers live in isolated `hosts/antigravity/` and `hosts/vscode/` subfolders so neither IDE pollutes the other:

```text
sdlc-portal/
├── README.md                              # Pack overview, dual-IDE install commands & helper prompts
├── SKILL.md                               # Single source-of-truth portable skill (copied by both installers)
├── templates/                             # Shared language-agnostic Stage 1–4 Markdown templates
├── scripts/                               # Shared pure-Python 3.11+ stdlib MCP App server (0 pip deps)
│   ├── portal_models.py                   # Data Models: 26 governed ## section schemas & helpers
│   ├── portal_policy.py                   # Core / Policy: Markdown ## slicer/splicer, card validator, 4-point Stage-Gate
│   ├── portal_adapters.py                 # Adapters: Workspace I/O, folder browser, scaffolder, .sdlc-reviews.json & state store
│   ├── portal_mcp_runtime.py              # Runtime Adapter: JSON-RPC 2.0 stdio transport & secret-redacted audit log
│   ├── sdlc_portal_mcp_server.py          # Coordinator: MCP tools + `ui://sdlc-portal/app.html` resource
│   └── sync_workspace.py                  # Antigravity hook helper syncing active `workspacePaths[0]`
├── ui/                                    # Shared self-contained MCP App UI (auto-adapts Side Pane vs. Inline Chat)
│   ├── app.css                            # Grounded Minimalist tonal styling (--color-* host tokens + inline/pane rules)
│   ├── app.mjs                            # MCP App client (@modelcontextprotocol/ext-apps)
│   ├── build_ui.py                        # Pure-Python bundler -> ui/portal.html
│   └── portal.html                        # Built single-file MCP App resource
├── hosts/                                 # Thin IDE-specific host adapters (zero duplicated core logic)
│   ├── antigravity/                       # Antigravity Side-Pane plugin (`~/.gemini/config/plugins/sdlc-portal`)
│   │   ├── plugin.json
│   │   ├── hooks.json
│   │   ├── README.md
│   │   ├── assets/logo.svg
│   │   ├── scripts/run-workspace-sync.cmd
│   │   └── install.py
│   └── vscode/                            # VS Code Agent Plugin & `.vscode/mcp.json` host (`~/.copilot/plugins/sdlc-portal`)
│       ├── plugin.json                    # Agent Plugins 1.0 manifest
│       ├── README.md                      # Global plugin & corporate per-workspace `.vscode/mcp.json` guide
│       ├── assets/logo.svg
│       └── install.py
└── tests/
    └── test_sdlc_portal.py                # Unit + JSON-RPC MCP + dual-host installer tests
```

---

## Installation

Always **install/copy** into your local user config directory via the host's `install.py` (never mount directly from a `kits/` Git checkout).

### 1. Antigravity (`hosts/antigravity/install.py`)

```bash
# Linux / macOS
python3 mcp-packs/sdlc-portal/hosts/antigravity/install.py

# Windows (PowerShell)
python .\mcp-packs\sdlc-portal\hosts\antigravity\install.py
```
Installs into `~/.gemini/config/plugins/sdlc-portal` with `aux_pane` Side-Pane docking and automatic `SessionStart`/`PreInvocation` project binding.

### 2. Visual Studio Code (`hosts/vscode/install.py`)

**Option A — Global VS Code Agent Plugin (install once per machine):**
```powershell
# Windows (PowerShell)
python .\mcp-packs\sdlc-portal\hosts\vscode\install.py

# Linux / macOS
python3 mcp-packs/sdlc-portal/hosts/vscode/install.py
```
Installs into `~/.copilot/plugins/sdlc-portal` (with Agent Plugins 1.0 `plugin.json` + `mcp.json` bound automatically to `"${workspaceFolder}"`) and prints the exact `"chat.plugins.enabled"` / `"chat.pluginLocations"` block for your VS Code `settings.json`.

**Option B — Per-Workspace `.vscode/mcp.json` (for locked-down corporate VS Code setups):**
```powershell
python .\mcp-packs\sdlc-portal\hosts\vscode\install.py --workspace C:\path\to\your\repo
```
Also writes `<repo>/.vscode/mcp.json` (`"type": "stdio"`, `"cwd": "${workspaceFolder}"`) and `<repo>/.github/skills/sdlc-portal/SKILL.md` so no global plugin settings are required.

---

## Rebuilding & Running Tests

```bash
python3 mcp-packs/sdlc-portal/ui/build_ui.py
python3 -m unittest discover -s mcp-packs/sdlc-portal/tests -v
```

---

## Optional Helper Prompts

- `"Open the Guided SDLC Doc Portal for this project."`
- `"Propose 3 starter options (Minimal v1, Standard, Strict) for Product Goal and F01 Feature Overview in the SDLC Doc Portal."`
- `"Audit my current feature docs for ambiguities, [OPEN] questions, or boundary leaks and post 3-option review cards to the Portal."`
- `"Run the 4-point Stage-Gate Readiness Check on this repo before we start Stage 5 coding."`
