# Guided SDLC Doc Portal (`sdlc-portal`)

Grounded Minimalist **Antigravity Side-Pane MCP App + Agent Skill** (`v1.1.0`) that automatically binds to whichever project workspace you open and turns plain Git-tracked Markdown specifications (`AGENTS.md`, `docs/product.md`, `docs/architecture.md`, `docs/features/00-backlog.md`, `feature-overview.md`, `engineering-design.md`) into an interactive, section-by-section **SDLC Project Builder**—with zero repo clutter, zero Node/npm build requirement, and zero external CDN dependencies.

---

## Key Design Principles

1. **Zero Repo Pollution & Automatic Per-Project Binding (`hooks.json`):**
   - Installed once per machine (`~/.gemini/config/plugins/sdlc-portal`) and scoped strictly to the **Project Side Pane (`aux_pane`)**—never cluttering the global left sidebar.
   - A silent 10ms cross-platform `SessionStart` / `PreInvocation` hook (`run-workspace-sync.cmd` -> `sync_workspace.py`) automatically binds the Portal to your open Antigravity workspace (`workspacePaths[0]`), while also offering a clickable visual sub-project & folder picker when opened from a parent workspace folder.
   - Target repositories contain **only clean Markdown** (`AGENTS.md`, `docs/*.md`, `docs/.sdlc-reviews.json`)—and only when you opt in by clicking **Initialize Guided SDLC Docs**.
2. **Focused `## Section` Slicing + Live GFM / A-Frame Mermaid SVG Rendering:**
   - View or edit one bite-sized `##` section at a time (or toggle `Full Document`), complete with built-in reference examples and a zero-CDN interactive A-Frame SVG flowchart engine.
3. **Unified 3-Option `Adopt / Append / Tweak` AI Card Primitive (`docs/.sdlc-reviews.json` v1.2):**
   - **`draft` (`Draft 3 Starters`):** Proposes 3 differently scoped drafts (`Minimal v1 (Recommended)`, `Standard`, `Strict`) for blank or early sections so the human actively chooses scope.
   - **`review` (Gap & Boundary Audit):** Flags vague wording, unresolved `[OPEN]` decisions, Stage 1–3 implementation leaks, or Stage 4 boundary violations with 3 ready-to-adopt fixes.
   - **`spike_fact` (Post-Spike External Fact Capture, `mode: "append"`):** Appends proven external API/SDK/cmdlet quirks directly onto `docs/architecture.md › ## Verified External System Facts` without overwriting existing bullets.
4. **4-Point Stage-Gate Readiness Check:**
   - Deterministically audits (1) `0` empty governed sections, (2) `0` `[OPEN]` tags, (3) `0` Stage 1–3 code/SDK leaks, and (4) `0` open `review` blockers before Stage 5 coding begins.

---

## Package Layout (A-Frame Architecture)

```text
sdlc-portal/
├── README.md                              # Pack overview, install commands & helper prompts
├── SKILL.md                               # Portable agent skill (governed ## headings + 3-option cards)
├── templates/                             # Universal language-agnostic Stage 1–4 Markdown templates
├── scripts/                               # Pure-Python 3.11+ stdlib MCP App server (0 pip dependencies)
│   ├── portal_models.py                   # Data Models: 26 governed ## section schemas & helpers
│   ├── portal_policy.py                   # Core / Policy: Markdown ## slicer/splicer, card validator, 4-point Stage-Gate
│   ├── portal_adapters.py                 # Adapters: Workspace I/O, folder browser, scaffolder, .sdlc-reviews.json & state store
│   ├── portal_mcp_runtime.py              # Runtime Adapter: JSON-RPC 2.0 stdio transport & secret-redacted audit log
│   ├── sdlc_portal_mcp_server.py          # Coordinator: MCP tools + `ui://sdlc-portal/app.html` resource
│   └── sync_workspace.py                  # Silent hook handler syncing active `workspacePaths[0]`
├── ui/                                    # Self-contained MCP App UI (pure-Python bundler, 0 Node/CDN deps)
│   ├── app.css                            # Grounded Minimalist tonal surface styling (--color-* host tokens)
│   ├── app.mjs                            # MCP App client (@modelcontextprotocol/ext-apps)
│   ├── build_ui.py                        # Pure-Python bundler -> ui/portal.html
│   └── portal.html                        # Built single-file MCP App resource
├── plugin/                                # Antigravity plugin bundle (`~/.gemini/config/plugins/sdlc-portal`)
│   ├── plugin.json
│   ├── hooks.json                         # SessionStart & PreInvocation workspace-binding hook
│   ├── README.md
│   ├── assets/logo.svg
│   ├── skills/sdlc-portal/SKILL.md
│   └── scripts/
│       ├── install_plugin.py              # Cross-platform Windows/macOS/Linux in-place installer
│       └── run-workspace-sync.cmd         # Polyglot Windows cmd + POSIX sh hook launcher
└── tests/
    └── test_sdlc_portal.py                # Unit + JSON-RPC MCP + workspace-hook tests
```

---

## Installation (Linux, macOS, & Windows)

Always **copy/install** the plugin into `~/.gemini/config/plugins/sdlc-portal` using `install_plugin.py` (never mount directly from a `kits/` Git checkout):

```bash
# Linux / macOS
python3 mcp-packs/sdlc-portal/plugin/scripts/install_plugin.py

# Windows (PowerShell)
python .\mcp-packs\sdlc-portal\plugin\scripts\install_plugin.py
```

---

## Optional Helper Prompts

- `"Open the Guided SDLC Doc Portal for this project."`
- `"Propose 3 starter options (Minimal v1, Standard, Strict) for Product Goal and F01 Feature Overview in the SDLC Doc Portal."`
- `"Audit my current feature docs for ambiguities, [OPEN] questions, or boundary leaks and post 3-option review cards to the Portal."`
- `"Run the 4-point Stage-Gate Readiness Check on this repo before we start Stage 5 coding."`
