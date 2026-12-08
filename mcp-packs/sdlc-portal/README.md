# Guided SDLC Doc Portal (`sdlc-portal`)

Grounded Minimalist **Antigravity Side-Pane & Full-Page MCP App + Agent Skill** that turns any repository's plain Git-tracked Markdown specifications (`AGENTS.md`, `docs/product.md`, `docs/architecture.md`, `docs/features/00-backlog.md`, `feature-overview.md`, `engineering-design.md`) into an interactive, section-by-section **SDLC Project Builder**—with zero proprietary database, zero Node/npm build requirement, and zero external CDN dependencies.

---

## Why This Exists

AI coding agents perform dramatically better when a project keeps clean Stage 1–4 Markdown specs on disk. Humans, however, get fatigued reading and scrolling 800-line raw `.md` files—or watching an agent silently dump 300 lines of unreviewed text across files.

`sdlc-portal` keeps **100% plain Git-tracked Markdown** as the single source of truth while exposing a calm, progressive-disclosure workbench:
1. **Focused `## Section` Slicing + Live GFM / A-Frame Mermaid SVG Rendering:** View or edit one bite-sized `##` section at a time (or toggle `Full Document`), complete with built-in reference examples and a zero-CDN interactive A-Frame SVG flowchart engine.
2. **Collapsible, Bounded-Scroll Project Lifecycle Map:** Slide-out (or pinnable) project drawer housing repo switching, `+ Add Feature Slice`, and a bounded internal scrollbar so 20+ features never stretch the viewport.
3. **Unified 3-Option `Adopt / Append / Tweak` AI Card Primitive (`docs/.sdlc-reviews.json` v1.2):**
   - **`draft` (`Draft 3 Starters`):** Proposes 3 differently scoped drafts (`Minimal v1 (Recommended)`, `Standard`, `Strict`) for blank or early sections so the human actively chooses scope.
   - **`review` (Gap & Boundary Audit):** Flags vague wording, unresolved `[OPEN]` decisions, Stage 1–3 implementation leaks, or Stage 4 boundary violations with 3 ready-to-adopt fixes.
   - **`spike_fact` (Post-Spike External Fact Capture, `mode: "append"`):** Appends proven external API/SDK/cmdlet quirks directly onto `docs/architecture.md › ## Verified External System Facts` without overwriting existing bullets.
4. **4-Point Stage-Gate Readiness Check:** Deterministically audits (1) `0` empty governed sections, (2) `0` `[OPEN]` tags, (3) `0` Stage 1–3 code/SDK leaks, and (4) `0` open `review` blockers before Stage 5 coding begins.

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
│   ├── portal_adapters.py                 # Adapters: Workspace filesystem I/O, scaffolder, .sdlc-reviews.json & state store
│   ├── portal_mcp_runtime.py              # Runtime Adapter: JSON-RPC 2.0 stdio transport & secret-redacted audit log
│   └── sdlc_portal_mcp_server.py          # Coordinator: MCP tools + `ui://sdlc-portal/app.html` resource
├── ui/                                    # Self-contained MCP App UI (pure-Python bundler, 0 Node/CDN deps)
│   ├── app.css                            # Grounded Minimalist tonal surface styling (--color-* host tokens)
│   ├── app.mjs                            # MCP App client (@modelcontextprotocol/ext-apps)
│   ├── build_ui.py                        # Pure-Python bundler -> ui/portal.html
│   └── portal.html                        # Built single-file MCP App resource
├── plugin/                                # Antigravity plugin bundle (`~/.gemini/config/plugins/sdlc-portal`)
│   ├── plugin.json
│   ├── README.md
│   ├── assets/logo.svg
│   ├── skills/sdlc-portal/SKILL.md
│   └── scripts/install_plugin.py          # Cross-platform Windows/macOS/Linux in-place installer
└── tests/
    └── test_sdlc_portal.py                # Unit + JSON-RPC MCP end-to-end tests
```

---

## MCP Tools Exposed (`sdlc-portal_sdlc-portal`)

| Tool | Visibility | Tier | Purpose |
| :--- | :---: | :---: | :--- |
| `get_sdlc_portal_guide` | Model + App | `read` | Returns `sdlc-portal://guide` operational instructions. |
| `open_sdlc_portal` | Model + App (`aux_pane`, `global`) | `read` | Opens or focuses the Side-Pane / Full-Page Portal on `project_path` (`doc_path`, `section_heading`). |
| `sdlc_scaffold_project` | Model + App | `standard` | Idempotently scaffolds missing Stage 1–4 `.md` templates in `project_path` (never overwrites existing files). |
| `sdlc_post_guidance_card` | Model + App | `standard` | Posts a validated 3-Option + `(Recommended)` `draft`, `review`, or append-mode `spike_fact` card to `docs/.sdlc-reviews.json`. |
| `sdlc_stage_gate_check` | Model + App | `read` | Runs the deterministic 4-point Stage 5 Implementation Gate across `project_path`. |
| `sdlc_ui_action` | **App-Only** | `standard` | Handles live UI edits, 1-click option adoption/appending, feature creation, and stage-gate checks without consuming model tool tokens. |

---

## Installation (Linux, macOS, & Windows)

Always **copy/install** the plugin into `~/.gemini/config/plugins/sdlc-portal` using `install_plugin.py` (never mount directly from a `kits/` Git checkout):

```bash
# Linux / macOS
python3 mcp-packs/sdlc-portal/plugin/scripts/install_plugin.py

# Windows (PowerShell)
python .\mcp-packs\sdlc-portal\plugin\scripts\install_plugin.py
```

To rebuild `ui/portal.html` after editing `ui/app.css` or `ui/app.mjs`:

```bash
python3 mcp-packs/sdlc-portal/ui/build_ui.py
python3 -m unittest discover -s mcp-packs/sdlc-portal/tests -v
```

---

## Optional Helper Prompts

- `"Initialize Guided SDLC docs in this repository and open the SDLC Doc Portal."`
- `"Propose 3 starter options (Minimal v1, Standard, Strict) for Product Goal and F01 Feature Overview in the SDLC Doc Portal."`
- `"Audit my current feature docs for ambiguities, [OPEN] questions, or boundary leaks and post 3-option review cards to the Portal."`
- `"Run the 4-point Stage-Gate Readiness Check on this repo before we start Stage 5 coding."`
