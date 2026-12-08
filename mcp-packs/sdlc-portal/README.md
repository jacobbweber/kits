# Guided SDLC Doc Portal (`sdlc-portal`)

Grounded Minimalist **Antigravity Side-Pane MCP App + Agent Skill** (`v1.3.1`) built on `@modelcontextprotocol/ext-apps` and `agentskills.io` `SKILL.md` that turns plain Git-tracked Markdown specifications (`AGENTS.md`, `docs/product.md`, `docs/architecture.md`, `docs/features/00-backlog.md`, `feature-overview.md`, `engineering-design.md`) into an interactive, section-by-section **SDLC Project Builder**—with zero repo clutter, zero Node/npm build requirement, and zero external CDN dependencies.

> **Looking for a pure read-only Markdown viewer for Visual Studio Code?** Use [`scaffolds/vscode-markdown-portal/`](../../scaffolds/vscode-markdown-portal/README.md) instead (native zero-MCP, zero-AI VS Code extension `.vsix` that dynamically slices any repository's `.md` files by heading hierarchy).

---

## Architecture

```text
sdlc-portal/
├── README.md                              # Pack overview, install commands & helper prompts
├── SKILL.md                               # Portable skill (`sdlc-portal`)
├── templates/                             # Language-agnostic Stage 1–4 Markdown templates
├── scripts/                               # Pure-Python 3.11+ stdlib MCP App server (0 pip deps)
│   ├── portal_models.py                   # Data Models: 26 governed ## section schemas & helpers
│   ├── portal_policy.py                   # Core / Policy: Markdown ## slicer/splicer, card validator, 4-point Stage-Gate
│   ├── portal_adapters.py                 # Adapters: Workspace I/O, folder browser, scaffolder, .sdlc-reviews.json & state store
│   ├── portal_mcp_runtime.py              # Runtime Adapter: JSON-RPC 2.0 stdio transport & secret-redacted audit log
│   ├── sdlc_portal_mcp_server.py          # Coordinator: MCP tools + `ui://sdlc-portal/app.html` resource
│   └── sync_workspace.py                  # Antigravity hook helper syncing active `workspacePaths[0]`
├── ui/                                    # Self-contained MCP App UI (`Dark Slate`, `Midnight Blue`, `Paper on Dark`)
│   ├── app.css                            # Grounded Minimalist tonal styling & paper grain themes
│   ├── app.mjs                            # MCP App client (@modelcontextprotocol/ext-apps)
│   ├── build_ui.py                        # Pure-Python bundler -> ui/portal.html
│   └── portal.html                        # Built single-file MCP App resource
├── hosts/
│   └── antigravity/                       # Antigravity Side-Pane plugin (`~/.gemini/config/plugins/sdlc-portal`)
│       ├── plugin.json
│       ├── hooks.json
│       ├── README.md
│       ├── assets/logo.svg
│       ├── scripts/run-workspace-sync.cmd
│       └── install.py
└── tests/
    └── test_sdlc_portal.py                # Unit + JSON-RPC MCP + installer tests
```

---

## Installation (Antigravity)

Always **install/copy** into your local user config directory via `install.py` (never mount directly from a `kits/` Git checkout):

```bash
# Linux / macOS
python3 mcp-packs/sdlc-portal/hosts/antigravity/install.py

# Windows (PowerShell)
python .\mcp-packs\sdlc-portal\hosts\antigravity\install.py
```

Installs into `~/.gemini/config/plugins/sdlc-portal` with `aux_pane` Side-Pane docking and automatic `SessionStart`/`PreInvocation` project binding.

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
